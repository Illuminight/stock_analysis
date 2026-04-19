import os
from typing import List
from datetime import datetime, timezone
import pandas as pd
import logging

from src.config.settings import settings
from src.domain.models import StandardizedTrade
from src.domain.engine import TradeProcessor
from src.infrastructure.loaders.csv_loader import load_csv_trades
from src.infrastructure.loaders.deposit_loader import load_deposits_withdrawals
from src.infrastructure.binance.extractor import BinanceExtractor
from src.application.session_cache import session

logger = logging.getLogger(__name__)

class ProcessingPipeline:
    """
    Orquestra as etapas de processamento.
    """
    def __init__(self, workspace_dir: str):
        self.workspace_dir = workspace_dir
        self.history_dir = os.path.join(workspace_dir, "history")
        self.cache_dir = os.path.join(workspace_dir, "cache")
        session.init_qm(self.cache_dir)

    def _ensure_all_quotes(self, trades: List[StandardizedTrade]):
        """Garante cotações para todos os pares e USDT/BRL no período analisado."""
        if not trades:
            return
            
        start_dt = min(t.dt_utc for t in trades)
        end_dt = max(t.dt_utc for t in trades)
        
        # Garante cotação global USDTBRL
        session.qm.ensure_quotes("USDTBRL", start_dt, end_dt)
        
        # O deposit_loader já chamou ensure_quotes() individualmente para deps se precisasse.
        # Mas para as trades CSV precisamos garantir:
        pairs = {t.symbol for t in trades}
        for symbol in pairs:
            # Ignora fiat e stable equivalents que já não geram klines ou são 1:1
            if symbol.endswith("BRL") and symbol != "USDTBRL":
                # Ex: ETHBRL. Garante que tem candle (se a Binance oferecer)
                try:
                    session.qm.ensure_quotes(symbol, start_dt, end_dt)
                except Exception:
                    pass
            elif symbol != "USDTBRL":
                try:
                    session.qm.ensure_quotes(symbol, start_dt, end_dt)
                except Exception:
                    pass

    def run(self, force_fetch: bool = False, step_usdt: float = settings.step_default) -> pd.DataFrame:
        """Executa a pipeline e armazena resultado no cache de sessão."""
        if not force_fetch and session.processed_df is not None:
             logger.info("Usando DataFrame do cache em memória.")
             return session.processed_df

        logger.info("Iniciando processamento completo da WAP Engine...")
        
        # 1. (Opcional) Extrator via API se chaves existirem
        if force_fetch and settings.has_api_credentials:
            extractor = BinanceExtractor(settings.binance_api_key, settings.binance_api_secret)
            extractor.sync_deposits()
            extractor.sync_withdrawals()
            # Precisaria dos symbols para sync trades (pegar dos CSV carregados é uma boa ideia, mas foge do escopo simples)

        # 2. Carregar Trades do CSV
        csv_trades = load_csv_trades(self.history_dir)
        
        # 3. Carregar Depositos e Saques (requer o QM para pegar PM)
        # Primeiro prepara o QM garantindo que ele baixe o preço das moedas necessárias
        # Para isso a gente passa o qm pro loader local (que já pega o symbol + "USDT")
        dep_saq_trades = load_deposits_withdrawals(self.history_dir, qm=session.qm)
        
        # 4. Combinar tudo
        all_trades = csv_trades + dep_saq_trades
        all_trades.sort(key=lambda t: t.dt_utc)
        
        if not all_trades:
            logger.warning("Nenhum evento carregado.")
            empty_df = pd.DataFrame()
            session.processed_df = empty_df
            return empty_df
            
        # 5. Garantir Cotações Históricas (faz chamadas batch via QuotationManager TTL)
        self._ensure_all_quotes(all_trades)
        
        # 6. Processar na Engine
        current_usdtbrl = session.price_service.get_rate_usdt_brl(datetime.now(timezone.utc))
        processor = TradeProcessor(market_data=session.price_service)
        result_df = processor.process_trades(all_trades, step_usdt=step_usdt, current_usdtbrl=current_usdtbrl)
        
        session.processed_df = result_df
        return result_df
