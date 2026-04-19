import pytest
from datetime import datetime
from decimal import Decimal

from src.domain.constants import ZERO
from src.domain.engine import AssetPosition, TradeProcessor
from src.domain.models import StandardizedTrade, TradeSide


# Mock do Market Data
class MockMarketData:
    def convert_to_reporting(self, amount: Decimal, currency: str, date: datetime) -> tuple[Decimal, Decimal]:
        # Simplificação: USDT = 1:1, BRL = 5x USDT
        val_usdt = amount
        if currency == "BRL":
            val_usdt = amount / Decimal('5')
            val_brl = amount
        else:
            val_brl = amount * Decimal('5')
        return val_usdt, val_brl
        
    def get_rate_usdt_brl(self, date: datetime) -> float:
        return 5.0


@pytest.fixture
def dummy_trade(sample_datetime):
    def _make(side: TradeSide, qty: str, price: str, fee_amt: str = "0", fee_cur: str = "USDT", trade_id=None, base: str = "BTC", quote: str = "USDT"):
        symbol = f"{base}{quote}"
        return StandardizedTrade(
            dt_utc=sample_datetime,
            exchange="Binance",
            symbol=symbol,
            base_asset=base,
            quote_asset=quote,
            side=side,
            price=Decimal(price),
            qty=Decimal(qty),
            amount_quote=Decimal(price) * Decimal(qty),
            trade_id=trade_id,
            fee_amount=Decimal(fee_amt),
            fee_currency=fee_cur,
        )
    return _make


# ─── Testes de AssetPosition ──────────────────────────────────────────────────

def test_buy_first_position_wap():
    pos = AssetPosition("BTC")
    pos.buy(qty=Decimal("1.0"), price_usdt=Decimal("50000"), price_brl=Decimal("250000"))
    
    assert pos.inventory == Decimal("1.0")
    assert pos.avg_price_usdt == Decimal("50000")
    assert pos.avg_price_brl == Decimal("250000")
    assert pos.total_cost_usdt == Decimal("50000")

def test_buy_second_position_wap():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("1.0"), Decimal("50000"), Decimal("250000"))
    # Compra mais caro (aumenta o PM)
    pos.buy(Decimal("1.0"), Decimal("60000"), Decimal("300000"))
    
    assert pos.inventory == Decimal("2.0")
    assert pos.avg_price_usdt == Decimal("55000")  # (50k + 60k) / 2
    assert pos.total_cost_usdt == Decimal("110000")

def test_sell_reduces_inventory():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("2.0"), Decimal("50000"), Decimal("250000"))
    pnl = pos.sell(Decimal("1.0"), Decimal("60000"), Decimal("300000"))
    
    assert pos.inventory == Decimal("1.0")
    assert pos.avg_price_usdt == Decimal("50000")  # PM não muda na venda
    assert pos.total_cost_usdt == Decimal("50000")
    assert pnl["USDT"] == Decimal("10000")

def test_sell_full_resets_position():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("1.0"), Decimal("50000"), Decimal("250000"))
    pos.sell(Decimal("1.0"), Decimal("60000"), Decimal("300000"))
    
    assert pos.inventory == ZERO
    assert pos.avg_price_usdt == ZERO
    assert pos.total_cost_usdt == ZERO

def test_sell_pnl_positive():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("1.0"), Decimal("50000"), Decimal("250000"))
    pnl = pos.sell(Decimal("1.0"), Decimal("60000"), Decimal("300000"))
    assert pnl["USDT"] == Decimal("10000")
    assert pnl["BRL"] == Decimal("50000")

def test_sell_pnl_negative():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("1.0"), Decimal("50000"), Decimal("250000"))
    pnl = pos.sell(Decimal("1.0"), Decimal("40000"), Decimal("200000"))
    assert pnl["USDT"] == Decimal("-10000")

def test_fee_increases_pm():
    pos = AssetPosition("BTC")
    pos.buy(qty=Decimal("1.0"), price_usdt=Decimal("50000"), price_brl=Decimal("250000"), fee_usdt=Decimal("500"))
    
    # Custo = (1.0 * 50k) + 500 = 50500
    assert pos.total_cost_usdt == Decimal("50500")
    assert pos.avg_price_usdt == Decimal("50500")

def test_transfer_out_no_pnl():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("2.0"), Decimal("50000"), Decimal("250000"))
    # Saque
    pos.transfer_out(Decimal("1.0"))
    
    assert pos.inventory == Decimal("1.0")
    assert pos.avg_price_usdt == Decimal("50000")  # PM não muda
    assert pos.total_cost_usdt == Decimal("50000") # Custo reduziu pela metade

def test_transfer_in_recalculates_pm():
    pos = AssetPosition("BTC")
    pos.buy(Decimal("1.0"), Decimal("50000"), Decimal("250000"))
    # Depósito a 60k
    pos.transfer_in(Decimal("1.0"), Decimal("60000"), Decimal("300000"))
    
    assert pos.inventory == Decimal("2.0")
    assert pos.avg_price_usdt == Decimal("55000")


# ─── Testes do Motor Inteiro ────────────────────────────────────────────────

def test_process_multiple_trades_fifo(dummy_trade):
    processor = TradeProcessor(market_data=MockMarketData())
    
    trades = [
        dummy_trade(TradeSide.BUY, "1.0", "50000"),
        dummy_trade(TradeSide.BUY, "1.0", "60000"),
        dummy_trade(TradeSide.SELL, "1.0", "70000"),
    ]
    
    df = processor.process_trades(trades)
    
    assert len(df) == 3
    # Check snap da primeira trade
    assert df.loc[0, "Estoque"] == Decimal("1.0")
    assert df.loc[0, "PM (USDT)"] == Decimal("50000")
    
    # Check snap da segunda trade
    assert df.loc[1, "Estoque"] == Decimal("2.0")
    assert df.loc[1, "PM (USDT)"] == Decimal("55000")
    
    # Check snap da terceira trade
    assert df.loc[2, "Estoque"] == Decimal("1.0")
    assert df.loc[2, "PM (USDT)"] == Decimal("55000")
    assert df.loc[2, "Realizado (USDT)"] == Decimal("15000")  # (70k - 55k) * 1

def test_cross_pair_quote_update(dummy_trade):
    processor = TradeProcessor(market_data=MockMarketData())
    
    trades = [
        # Injeta USDT (depósito) para ter saldo
        dummy_trade(TradeSide.BUY, "100000", "1.0", trade_id="DEP_1", base="USDT", quote="USDT"),
        # Compra BTC com USDT
        dummy_trade(TradeSide.BUY, "1.0", "60000", base="BTC", quote="USDT")
    ]
    
    df = processor.process_trades(trades)
    
    # Snapshot logo após a compra de BTC
    # O estoque do quote asset (USDT) deve ter caído em 60k
    assert df.loc[1, "Estoque Par"] == Decimal("40000")
    assert df.loc[1, "Estoque"] == Decimal("1.0")  # BTC

def test_deposit_withdrawal_eventos_especiais(dummy_trade):
    processor = TradeProcessor(market_data=MockMarketData())
    
    trades = [
        dummy_trade(TradeSide.BUY, "2.0", "50000", trade_id="DEP_123"), # Tipo Depósito
        dummy_trade(TradeSide.SELL, "1.0", "60000", trade_id="SAQ_123"), # Tipo Saque
    ]
    
    df = processor.process_trades(trades)
    
    assert df.loc[0, "Tipo"] == "Depósito"
    assert df.loc[0, "Operacao"] == "C"
    
    assert df.loc[1, "Tipo"] == "Saque"
    assert df.loc[1, "Operacao"] == "V"
    assert df.loc[1, "Estoque"] == Decimal("1.0")
    # Saque não tem PnL
    assert df.loc[1, "Realizado (USDT)"] == ZERO
