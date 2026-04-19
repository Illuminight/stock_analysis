import pytest
import os
import pandas as pd
from datetime import datetime, timezone
from src.infrastructure.market_data.quotation_manager import QuotationManager

@pytest.fixture
def temp_cache_dir(tmp_path):
    d = tmp_path / "cache"
    d.mkdir()
    return str(d)

def test_qm_load_save_cache(temp_cache_dir):
    qm = QuotationManager(temp_cache_dir)
    symbol = "BTCUSDT"
    
    df = pd.DataFrame([
        {
            "open_time": pd.Timestamp("2024-01-01 00:00:00", tz="UTC"),
            "open": 40000.0, "high": 41000.0, "low": 39000.0, "close": 40500.0,
            "close_time": pd.Timestamp("2024-01-01 00:14:59.999", tz="UTC")
        }
    ])
    
    qm._save_cache(symbol, df)
    
    # Reload inside new object
    qm2 = QuotationManager(temp_cache_dir)
    loaded = qm2._load_cache(symbol)
    
    assert loaded is not None
    assert len(loaded) == 1
    assert loaded.iloc[0]["close"] == 40500.0

def test_qm_get_price(temp_cache_dir):
    qm = QuotationManager(temp_cache_dir)
    symbol = "BTCUSDT"
    
    # Adicionar 2 linhas de cache
    df = pd.DataFrame([
        {
            "open_time": pd.Timestamp("2024-01-01 10:00:00", tz="UTC"),
            "open": 40000.0, "high": 40000.0, "low": 40000.0, "close": 40000.0,
            "close_time": pd.Timestamp("2024-01-01 10:14:59.999", tz="UTC")
        },
        {
            "open_time": pd.Timestamp("2024-01-01 10:15:00", tz="UTC"),
            "open": 41000.0, "high": 41000.0, "low": 41000.0, "close": 41000.0,
            "close_time": pd.Timestamp("2024-01-01 10:29:59.999", tz="UTC")
        }
    ])
    qm._save_cache(symbol, df)
    
    # Timestamp exato
    ts1 = pd.Timestamp("2024-01-01 10:00:00", tz="UTC")
    assert qm.get_price(symbol, ts1) == 40000.0
    
    # Timestamp mais próximo do segundo (10:14 é mais perto do 10:15 do que do 10:00? Diferença: 14 min pro 10:00, 1 min pro 10:15)
    ts2 = pd.Timestamp("2024-01-01 10:14:00", tz="UTC")
    assert qm.get_price(symbol, ts2) == 41000.0
    
    # String parse
    assert qm.get_price(symbol, "2024-01-01 10:15:00") == 41000.0
