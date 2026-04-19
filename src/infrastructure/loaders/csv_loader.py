import os
import glob
import re
import logging
from decimal import Decimal
import pandas as pd
from datetime import timezone

from src.domain.models import StandardizedTrade, TradeSide
from src.domain.constants import KNOWN_QUOTES
from src.infrastructure.loaders.broker_registry import load_brokers_mapping, infer_broker

logger = logging.getLogger(__name__)

BASE_CURRENCIES = [
    "BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "DOT", "AVAX", "MATIC",
    "LINK", "UNI", "AAVE", "PEPE", "BONK", "BTTC", "SHIB", "USDT", "USDC", "BUSD",
]

def _split_pair(pair: str) -> tuple[str, str]:
    for quote in KNOWN_QUOTES:
        if pair.endswith(quote):
            base = pair[: -len(quote)]
            if base:
                return base, quote
    for base in BASE_CURRENCIES:
        if pair.startswith(base):
            quote = pair[len(base):]
            if quote:
                return base, quote
    raise ValueError(f"Não foi possível decompor o par: {pair}")

def _extract_amount_and_currency(value) -> tuple[Decimal, str]:
    value = str(value).strip()
    if not value or value == "0" or value.lower() == "nan":
        return Decimal('0'), ""
    try:
        return Decimal(value), ""
    except:
        pass
    match = re.match(r"^([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)([A-Za-z]+)$", value)
    if match:
        return Decimal(match.group(1)), match.group(2).upper()
    match = re.match(r"^([A-Za-z]+)([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)$", value)
    if match:
        return Decimal(match.group(2)), match.group(1).upper()
    raise ValueError(f"Não extraiu valor de: {value}")


def load_csv_trades(history_dir: str) -> list[StandardizedTrade]:
    mapping = load_brokers_mapping(history_dir)
    pattern = os.path.join(history_dir, "*.csv")
    all_csvs = sorted(glob.glob(pattern))
    
    files = []
    for f in all_csvs:
        basename = os.path.basename(f).lower()
        if any(basename.startswith(key.lower()) for key in mapping.keys()):
            files.append(f)
            
    if not files:
        logger.info(f"Nenhum arquivo de trade CSV encontrado em {history_dir}")
        return []
        
    dfs = []
    for f in files:
        df = pd.read_csv(f, dtype=str)
        df.columns = df.columns.str.strip()
        df["Corretora"] = infer_broker(f, mapping)
        dfs.append(df)
        
    combined = pd.concat(dfs, ignore_index=True)
    combined = combined.drop_duplicates()
    
    # Parse das colunas
    trades = []
    for _, row in combined.iterrows():
        try:
            dt = pd.to_datetime(row['Date(UTC)'])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            
            pair = str(row['Pair'])
            base, quote = _split_pair(pair)
            
            qty, _ = _extract_amount_and_currency(row['Executed'])
            amount_quote, _ = _extract_amount_and_currency(row['Amount'])
            fee, fee_currency = _extract_amount_and_currency(row['Fee'])
            
            if not fee_currency:
                fee_currency = "BNB" # Fallback comum
                
            price = Decimal(str(row['Price'])) if 'Price' in row else amount_quote / qty
            
            trades.append(StandardizedTrade(
                dt_utc=dt,
                exchange=str(row['Corretora']),
                symbol=pair,
                base_asset=base,
                quote_asset=quote,
                side=TradeSide.BUY if str(row['Side']).upper() == 'BUY' else TradeSide.SELL,
                price=price,
                qty=qty,
                amount_quote=amount_quote,
                fee_amount=fee,
                fee_currency=fee_currency
            ))
        except Exception as e:
            logger.warning(f"Ignorando linha inválida: {row.to_dict()} - {e}")
            
    # Ordenar chronologicamente
    trades.sort(key=lambda x: x.dt_utc)
    return trades
