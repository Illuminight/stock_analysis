import os
import logging
from typing import List
from datetime import datetime, timezone

from contextlib import contextmanager

from src.infrastructure.binance.api_client import BinanceAPIClient
from src.config.settings import get_config, save_config

logger = logging.getLogger(__name__)

class BinanceExtractor:
    """Sincronizador incremental de dados da API da Binance."""
    
    def __init__(self, api_key: str, api_secret: str):
        self.client = BinanceAPIClient(api_key, api_secret)
        self.state = self._load_state()

    def _load_state(self) -> dict:
        return get_config("sync_state", {
            "trades": {}, 
            "deposits": 0, 
            "withdrawals": 0,
            "converts": 0
        })

    def _save_state(self):
        save_config("sync_state", self.state)

    def sync_trades(self, symbols: List[str]) -> list[dict]:
        """Sincroniza trades e retorna lista de raw data para os loaders consumirem."""
        logger.info(f"Sincronizando trades para os símbolos: {symbols}")
        
        new_trades = []
        for symbol in symbols:
            last_id = self.state["trades"].get(symbol, -1)
            
            while True:
                params = {
                    "symbol": symbol,
                    "fromId": last_id + 1,
                    "limit": 1000
                }
                
                try:
                    trades = self.client.get("/api/v3/myTrades", params=params)
                except Exception as e:
                    logger.error(f"Erro em myTrades para {symbol}: {e}")
                    break
                    
                if not trades:
                    break
                    
                new_trades.extend(trades)
                last_id = trades[-1]['id']
                self.state["trades"][symbol] = last_id
                
                if len(trades) < 1000:
                    break
                    
        if new_trades:
            self._save_state()
            
        return new_trades

    def sync_deposits(self) -> list[dict]:
        logger.info("Sincronizando depósitos...")
        last_time = self.state.get("deposits", 0)
        if last_time == 0:
            last_time = int(datetime(2017, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
            
        end_time = int(datetime.now(timezone.utc).timestamp() * 1000)
        all_deposits = []
        
        while last_time < end_time:
            current_end = min(last_time + (90 * 24 * 60 * 60 * 1000), end_time)
            params = {
                "startTime": last_time,
                "endTime": current_end,
                "limit": 1000
            }
            try:
                data = self.client.get("/sapi/v1/capital/deposit/hisrec", params=params)
                if data:
                    all_deposits.extend(data)
            except Exception as e:
                logger.error(f"Erro em deposits: {e}")
                break
            last_time = current_end + 1
            
        if all_deposits:
            self.state["deposits"] = all_deposits[-1]['insertTime']
            self._save_state()
            
        return all_deposits

    def sync_withdrawals(self) -> list[dict]:
        logger.info("Sincronizando saques...")
        last_time = self.state.get("withdrawals", 0)
        if last_time == 0:
            last_time = int(datetime(2017, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
            
        end_time = int(datetime.now(timezone.utc).timestamp() * 1000)
        all_withdrawals = []
        
        while last_time < end_time:
            current_end = min(last_time + (90 * 24 * 60 * 60 * 1000), end_time)
            params = {
                "startTime": last_time,
                "endTime": current_end,
                "limit": 1000
            }
            try:
                data = self.client.get("/sapi/v1/capital/withdraw/history", params=params)
                if data:
                    all_withdrawals.extend(data)
            except Exception as e:
                logger.error(f"Erro em saques: {e}")
                break
            last_time = current_end + 1
            
        if all_withdrawals:
            # Pega o start mais recente pelo applyTime
            try:
                dt_str = all_withdrawals[-1]['applyTime']
                dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                self.state["withdrawals"] = int(dt.timestamp() * 1000)
                self._save_state()
            except:
                pass
                
        return all_withdrawals
