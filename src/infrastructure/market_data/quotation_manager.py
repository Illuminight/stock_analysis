"""
Quotation Manager — Cache local de cotações históricas da Binance.
"""
import os
import time
import logging
from datetime import datetime, timezone
import requests
import pandas as pd

logger = logging.getLogger(__name__)

BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
MAX_KLINES_PER_REQUEST = 1000
RATE_LIMIT_PAUSE = 0.2

# TTL de 1 hora para evitar checks repetidos na API na mesma sessão
CACHE_TTL_SECONDS = 3600


def _dt_to_ms(dt) -> int:
    if isinstance(dt, pd.Timestamp):
        dt = dt.to_pydatetime()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _fetch_klines(symbol: str, interval: str, start_ms: int, end_ms: int) -> list:
    all_klines = []
    current_start = start_ms
    
    while current_start < end_ms:
        params = {
            "symbol": symbol,
            "interval": interval,
            "startTime": current_start,
            "endTime": end_ms,
            "limit": MAX_KLINES_PER_REQUEST,
        }
        
        try:
            resp = requests.get(BINANCE_KLINES_URL, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except requests.exceptions.HTTPError as e:
            if resp.status_code == 400:
                logger.warning(f"Par {symbol} não disponível na Binance ({interval})")
                return []
            raise
        
        if not data:
            break
        
        all_klines.extend(data)
        last_close_time = data[-1][6]
        current_start = last_close_time + 1
        time.sleep(RATE_LIMIT_PAUSE)
    
    return all_klines


def _klines_to_df(klines: list) -> pd.DataFrame:
    if not klines:
        return pd.DataFrame(columns=["open_time", "open", "high", "low", "close", "close_time"])
    
    df = pd.DataFrame(klines, columns=[
        "open_time", "open", "high", "low", "close", "volume",
        "close_time", "quote_volume", "trades", "taker_buy_base",
        "taker_buy_quote", "ignore"
    ])
    
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df["close_time"] = pd.to_datetime(df["close_time"], unit="ms", utc=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)
    
    return df[["open_time", "open", "high", "low", "close", "close_time"]]


class QuotationManager:
    """Gerencia cotações históricas com cache local (.parquet) e TTL em memória."""
    
    def __init__(self, cache_dir: str, interval: str = "15m"):
        self.cache_dir = cache_dir
        self.interval = interval
        self._cache: dict[str, pd.DataFrame] = {}
        self._last_checked: dict[str, float] = {}  # symbol -> epoch ts (TTL)
        os.makedirs(cache_dir, exist_ok=True)
    
    def _cache_path(self, symbol: str) -> str:
        return os.path.join(self.cache_dir, f"{symbol}_{self.interval}.parquet")
    
    def _load_cache(self, symbol: str) -> pd.DataFrame | None:
        if symbol in self._cache:
            return self._cache[symbol]
        
        path = self._cache_path(symbol)
        if os.path.exists(path):
            df = pd.read_parquet(path)
            if "open_time" in df.columns:
                df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
            if "close_time" in df.columns:
                df["close_time"] = pd.to_datetime(df["close_time"], utc=True)
            self._cache[symbol] = df
            return df
        return None
    
    def _save_cache(self, symbol: str, df: pd.DataFrame):
        path = self._cache_path(symbol)
        df.to_parquet(path, index=False)
        self._cache[symbol] = df
    
    def ensure_quotes(self, symbol: str, start_dt: datetime, end_dt: datetime):
        """Garante cotações no período. Usa TTL para evitar redownloads repetidos."""
        now = time.time()
        last_check = self._last_checked.get(symbol, 0)
        
        # TTL: se checamos há menos de CACHE_TTL_SECONDS e o df está carregado, ignora
        # (A menos que quiséssemos dados MAIS novos que o momento anterior, mas o pipeline 
        # costuma processar até "hoje" na mesma execução).
        if (now - last_check) < CACHE_TTL_SECONDS and symbol in self._cache:
            return
            
        cached = self._load_cache(symbol)
        start_ms = _dt_to_ms(start_dt)
        end_ms = _dt_to_ms(end_dt)
        
        if cached is not None and len(cached) > 0:
            cached_start = _dt_to_ms(cached["open_time"].min())
            cached_end = _dt_to_ms(cached["close_time"].max())
            new_dfs = [cached]
            
            if start_ms < cached_start:
                logger.info(f"[{symbol}] Buscando dados anteriores...")
                klines = _fetch_klines(symbol, self.interval, start_ms, cached_start - 1)
                if klines:
                    new_dfs.insert(0, _klines_to_df(klines))
                else:
                    first_row = cached.iloc[:1].copy()
                    first_row["open_time"] = pd.to_datetime(start_ms, unit='ms', utc=True)
                    first_row["close_time"] = pd.to_datetime(start_ms, unit='ms', utc=True)
                    new_dfs.insert(0, first_row)
            
            if end_ms > cached_end:
                logger.info(f"[{symbol}] Atualizando dados recentes...")
                klines = _fetch_klines(symbol, self.interval, cached_end + 1, end_ms)
                if klines:
                    new_dfs.append(_klines_to_df(klines))
                else:
                    last_row = cached.iloc[-1:].copy()
                    last_row["open_time"] = pd.to_datetime(end_ms, unit='ms', utc=True)
                    last_row["close_time"] = pd.to_datetime(end_ms, unit='ms', utc=True)
                    new_dfs.append(last_row)
            
            if len(new_dfs) > 1:
                combined = pd.concat(new_dfs, ignore_index=True)
                combined = combined.drop_duplicates(subset=["open_time"]).sort_values("open_time").reset_index(drop=True)
                self._save_cache(symbol, combined)
        else:
            logger.info(f"[{symbol}] Download completo...")
            klines = _fetch_klines(symbol, self.interval, start_ms, end_ms)
            if klines:
                self._save_cache(symbol, _klines_to_df(klines))
            else:
                self._save_cache(symbol, pd.DataFrame(columns=["open_time", "open", "high", "low", "close", "close_time"]))
                
        self._last_checked[symbol] = now
    
    def get_price(self, symbol: str, timestamp) -> float | None:
        cached = self._load_cache(symbol)
        if cached is None or len(cached) == 0:
            return None
        
        if isinstance(timestamp, str):
            timestamp = pd.Timestamp(timestamp, tz="UTC")
        elif isinstance(timestamp, pd.Timestamp) and timestamp.tzinfo is None:
            timestamp = timestamp.tz_localize("UTC")
            
        open_time = pd.to_datetime(cached["open_time"], utc=True)
        time_diffs = (open_time - timestamp).abs()
        idx = time_diffs.idxmin()
        return float(cached.loc[idx, "close"])

    def get_current_price(self, symbol: str) -> float | None:
        """Obtém o preço mais recente carregado do símbolo."""
        cached = self._load_cache(symbol)
        if cached is None or len(cached) == 0:
            return None
        return float(cached.iloc[-1]["close"])
