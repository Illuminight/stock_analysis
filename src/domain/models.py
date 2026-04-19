"""
Modelos de dados do domínio.
"""
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator


class TradeSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class StandardizedTrade(BaseModel):
    """
    Trade normalizada de qualquer fonte (Binance trades, ordens, financeiro, etc.).
    """
    dt_utc: datetime
    exchange: str = "Binance"
    symbol: str           # Par original (ex: BTCUSDT)
    base_asset: str       # Ex: BTC
    quote_asset: str      # Ex: USDT
    side: TradeSide
    price: Decimal        # Preço unitário em quote currency
    qty: Decimal          # Quantidade do base asset
    amount_quote: Decimal # Valor total em quote currency (price * qty)
    
    trade_id: Optional[str] = None  # ID único para deduplicação
    
    # Informação de taxa
    fee_amount: Optional[Decimal] = None
    fee_currency: Optional[str] = None
    
    model_config = ConfigDict(frozen=True)
    
    @field_validator('qty')
    @classmethod
    def qty_must_be_positive(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError(f'qty deve ser positiva, recebi: {v}')
        return v
    
    @field_validator('price')
    @classmethod
    def price_must_be_non_negative(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError(f'price deve ser >= 0, recebi: {v}')
        return v
    
    @field_validator('amount_quote')
    @classmethod
    def amount_must_be_non_negative(cls, v: Decimal) -> Decimal:
        if v < 0:
            raise ValueError(f'amount_quote deve ser >= 0, recebi: {v}')
        return v

    def generate_dedup_key(self) -> str:
        """Gera chave de deduplicação quando trade_id não está disponível."""
        return f"{self.dt_utc.isoformat()}_{self.symbol}_{self.side.value}_{self.qty}_{self.price}"
