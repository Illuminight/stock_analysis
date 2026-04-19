from decimal import Decimal
from datetime import datetime
from src.domain.engine import MarketDataInterface
from src.infrastructure.market_data.quotation_manager import QuotationManager
from src.config.settings import settings

class PriceService(MarketDataInterface):
    """
    Adapter para integrar QuotationManager com a Engine WAP.
    Implementa as conversões BRL/USDT.
    """
    def __init__(self, qm: QuotationManager):
        self.qm = qm

    def convert_to_reporting(self, amount: Decimal, currency: str, date: datetime) -> tuple[Decimal, Decimal]:
        if amount == Decimal('0'):
            return Decimal('0'), Decimal('0')
            
        val_float = float(amount)
        currency_upper = currency.upper()
        
        if currency_upper in ('USD', 'USDT', 'USDC'):
            val_usdt = val_float
        else:
            if currency_upper == "BRL":
                usdtbrl = self.get_rate_usdt_brl(date)
                val_usdt = val_float / usdtbrl if usdtbrl else 0.0
            else:
                price_usdt = self.qm.get_price(f"{currency_upper}USDT", date)
                val_usdt = val_float * price_usdt if price_usdt else 0.0
        
        usdtbrl_rate = self.get_rate_usdt_brl(date)
        val_brl = val_usdt * usdtbrl_rate
        
        return Decimal(f"{val_usdt:.18f}"), Decimal(f"{val_brl:.18f}")

    def get_rate_usdt_brl(self, date: datetime) -> float:
        rate = self.qm.get_price("USDTBRL", date)
        if not rate:
            rate = self.qm.get_current_price("USDTBRL")
            if not rate:
                rate = settings.fallback_usdtbrl
        return rate
