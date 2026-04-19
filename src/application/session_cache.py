import pandas as pd
from typing import Optional
from src.infrastructure.market_data.quotation_manager import QuotationManager
from src.infrastructure.market_data.price_service import PriceService

class SessionCache:
    """
    Singleton que mantém estados pesados em memória para evitar re-instanciação 
    e leituras redundantes a cada chamada da API Flask.
    """
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(SessionCache, cls).__new__(cls)
            cls._instance._init_state()
        return cls._instance

    def _init_state(self):
        self.qm: Optional[QuotationManager] = None
        self.price_service: Optional[PriceService] = None
        self.processed_df: Optional[pd.DataFrame] = None
        self.inventory_summary: Optional[dict] = None
        self.last_pipeline_run: float = 0.0

    def init_qm(self, cache_dir: str):
        if not self.qm:
            self.qm = QuotationManager(cache_dir=cache_dir)
            self.price_service = PriceService(self.qm)

    def clear_df(self):
        self.processed_df = None
        self.inventory_summary = None
        
session = SessionCache()
