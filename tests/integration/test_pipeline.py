import pytest
import os
from src.application.pipeline import ProcessingPipeline
from src.application.session_cache import session

@pytest.fixture
def mock_workspace(tmp_path):
    wk_dir = tmp_path / "workspace"
    wk_dir.mkdir()
    (wk_dir / "history").mkdir()
    (wk_dir / "cache").mkdir()
    
    # Adicionar CSV simples na history pra executar o pipeline
    csv_content = """Date(UTC),Pair,Side,Price,Executed,Amount,Fee
2024-01-01 10:00:00,BTCUSDT,BUY,40000,0.5,20000,0.0005BNB
"""
    with open(wk_dir / "history" / "trades_binance_2024.csv", "w", encoding="utf-8") as f:
        f.write(csv_content)
        
    return str(wk_dir)

def test_pipeline_execution(mock_workspace, mocker):
    # Mockear ensure_quotes e requests pro QuotationManager não bater na rede real
    mocker.patch("src.infrastructure.market_data.quotation_manager._fetch_klines", return_value=[])
    
    # Limpar states do cache de sessao para o teste
    session.clear_df()
    
    pipeline = ProcessingPipeline(mock_workspace)
    df = pipeline.run(force_fetch=False)
    
    assert not df.empty
    assert len(df) == 1
    assert "Realizado (USDT)" in df.columns
    assert df.iloc[0]["Estoque"] == 0.5
    
    # Testar q o DataFrame agora está no SessionCache
    assert session.processed_df is not None
    assert session.processed_df.equals(df)

def test_pipeline_cache_skip(mock_workspace, mocker):
    mocker.patch("src.infrastructure.market_data.quotation_manager._fetch_klines", return_value=[])
    session.clear_df()
    
    pipeline = ProcessingPipeline(mock_workspace)
    df1 = pipeline.run(force_fetch=False)
    
    # Apagar o arquivo trade do disco para provar q usa da memoria
    os.remove(os.path.join(mock_workspace, "history", "trades_binance_2024.csv"))
    
    df2 = pipeline.run(force_fetch=False)
    
    assert df1.equals(df2)
