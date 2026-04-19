import pytest
import os
import pandas as pd
from decimal import Decimal
from src.infrastructure.loaders.csv_loader import load_csv_trades, _split_pair
from src.infrastructure.loaders.deposit_loader import load_deposits_withdrawals
from src.domain.models import TradeSide

def test_split_pair():
    assert _split_pair("BTCUSDT") == ("BTC", "USDT")
    assert _split_pair("ETHBRL") == ("ETH", "BRL")
    assert _split_pair("SOLETH") == ("SOL", "ETH")
    
    with pytest.raises(ValueError):
        _split_pair("UNKNOWNPAIR")

@pytest.fixture
def mock_history_dir(tmp_path):
    history_dir = tmp_path / "history"
    history_dir.mkdir()
    return str(history_dir)

def test_load_csv_trades(mock_history_dir):
    # Criar um CSV simulado de trades 
    # Formato do CSV do v3 que passava pra loader
    csv_content = """Date(UTC),Pair,Side,Price,Executed,Amount,Fee
2024-01-01 10:00:00,BTCUSDT,BUY,40000,0.5,20000,0.0005BNB
2024-01-02 10:00:00,ETHBRL,SELL,15000,2.0,30000,0.01ETH
"""
    file_path = os.path.join(mock_history_dir, "trades_binance_2024.csv")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(csv_content)
        
    trades = load_csv_trades(mock_history_dir)
    
    assert len(trades) == 2
    
    t1 = trades[0]
    assert t1.base_asset == "BTC"
    assert t1.quote_asset == "USDT"
    assert t1.side == TradeSide.BUY
    assert t1.qty == Decimal("0.5")
    assert t1.fee_currency == "BNB"
    assert t1.fee_amount == Decimal("0.0005")
    
    t2 = trades[1]
    assert t2.base_asset == "ETH"
    assert t2.quote_asset == "BRL"
    assert t2.side == TradeSide.SELL

def test_load_deposits_withdrawals(mock_history_dir):
    # Criar CSV simulado de depósito que suporte a leitura CSV pelo loader (usando os headers pt-BR)
    csv_content = """Data,Moeda,Valor,Rede,TXID,Status
2024-01-01 10:00:00,USDT,1000.0,TRX,tx123,Completed
2024-01-02 10:00:00,BTC,0.5,BTC,tx124,Completed
"""
    file_path = os.path.join(mock_history_dir, "Binance-Histórico-de-depósitos.csv")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(csv_content)
        
    trades = load_deposits_withdrawals(mock_history_dir, qm=None)
    
    # BTC é ignorado (só trades processam posições de BTC)
    # Por isso, deve retornar apenas USDT.
    assert len(trades) == 1
    t1 = trades[0]
    assert t1.base_asset == "USDT"
    assert t1.side == TradeSide.BUY
    assert t1.trade_id == "DEP_tx123"
    assert t1.qty == Decimal("1000.0")
