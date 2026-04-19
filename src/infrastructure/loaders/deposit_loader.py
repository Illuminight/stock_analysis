import os
import glob
import logging
from decimal import Decimal
import pandas as pd
from datetime import datetime, timezone

from src.domain.models import StandardizedTrade, TradeSide
from src.infrastructure.market_data.quotation_manager import QuotationManager

logger = logging.getLogger(__name__)

def _parse_date(date_str: str) -> datetime | None:
    date_str = str(date_str).strip()
    for fmt in ("%y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None

def _load_files(history_dir: str, file_pattern: str, event_type: str) -> pd.DataFrame:
    pattern = os.path.join(history_dir, file_pattern)
    files = sorted([f for f in glob.glob(pattern) if f.endswith('.xlsx') or f.endswith('.csv')])
    if not files:
        return pd.DataFrame()
        
    dfs = []
    for f in files:
        try:
            df = pd.read_csv(f, dtype=str) if f.endswith('.csv') else pd.read_excel(f, dtype=str)
            df.columns = df.columns.str.strip()
            df['_type'] = event_type
            exchange = os.path.basename(f).split("-Histórico-")[0]
            df['_exchange'] = exchange if exchange else "Binance"
            dfs.append(df)
        except Exception as e:
            logger.warning(f"Erro carregando {f}: {e}")
            
    if not dfs:
        return pd.DataFrame()
        
    combined = pd.concat(dfs, ignore_index=True)
    
    col_map = {}
    for col in combined.columns:
        col_lower = str(col).strip().lower()
        if 'data' in col_lower or 'date' in col_lower: col_map[col] = 'Data'
        elif col_lower == 'moeda': col_map[col] = 'Moeda'
        elif col_lower == 'valor': col_map[col] = 'Valor'
        elif col_lower == 'taxa': col_map[col] = 'Taxa'
        elif 'txid' in col_lower or 'tx id' in col_lower or 'hash' in col_lower: col_map[col] = 'TXID'
        elif 'status' in col_lower: col_map[col] = 'Status'
        
    combined.rename(columns=col_map, inplace=True)
    if 'Status' in combined.columns:
        combined = combined[combined['Status'].str.lower().str.strip() == 'completed'].copy()
        
    dedup_cols = [c for c in ['Data', 'Moeda', 'Valor', 'TXID'] if c in combined.columns]
    return combined.drop_duplicates(subset=dedup_cols)

def load_deposits_withdrawals(history_dir: str, qm: QuotationManager | None = None) -> list[StandardizedTrade]:
    deposits = _load_files(history_dir, "*-Histórico-de-depósitos*.*", "DEP")
    withdrawals = _load_files(history_dir, "*-Histórico-de-saques*.*", "SAQ")
    
    combined = pd.concat([deposits, withdrawals], ignore_index=True) if not deposits.empty or not withdrawals.empty else pd.DataFrame()
    
    if combined.empty:
        return []
        
    trades = []
    for _, row in combined.iterrows():
        dt = _parse_date(row['Data'])
        if not dt: continue
        
        coin = str(row['Moeda']).upper()
        if coin == "BTC": continue # Ignorado conforme regra do WAP engine
        
        qty = Decimal(str(row['Valor']))
        is_dep = row['_type'] == 'DEP'
        
        price = Decimal('1')
        if qm and coin not in ("USDT", "BUSD", "USDC", "FDUSD", "TUSD", "BRL"):
            try:
                qm.ensure_quotes(f"{coin}USDT", dt, dt)
                p = qm.get_price(f"{coin}USDT", dt)
                if p: price = Decimal(str(p))
            except Exception:
                pass
                
        txid = str(row.get('TXID', '')).strip()
        if not txid or txid == 'nan':
            txid = f"{row['_type']}_{dt.isoformat()}_{qty}"
        
        trade_id = f"DEP_{txid}" if is_dep else f"SAQ_{txid}"
        
        fee = Decimal('0')
        fee_cur = ""
        if not is_dep and 'Taxa' in row and pd.notna(row['Taxa']):
            try:
                fee = Decimal(str(row['Taxa']))
                fee_cur = str(row.get('Moeda da taxa', coin)).upper()
                if fee_cur == 'NAN': fee_cur = coin
            except:
                pass
                
        trades.append(StandardizedTrade(
            dt_utc=dt,
            exchange=str(row['_exchange']),
            symbol=f"{coin}USDT",
            base_asset=coin,
            quote_asset="USDT",
            side=TradeSide.BUY if is_dep else TradeSide.SELL,
            price=price,
            qty=qty,
            amount_quote=price * qty,
            trade_id=trade_id,
            fee_amount=fee,
            fee_currency=fee_cur
        ))
        
    trades.sort(key=lambda x: x.dt_utc)
    return trades
