import os
import yaml
import logging

logger = logging.getLogger(__name__)

def load_brokers_mapping(history_dir: str) -> dict:
    """Lê o mapeamento de prefixos -> Corretoras do brokers.yaml"""
    # Assuming brokers.yaml is at the project root
    yaml_path = os.path.join(os.path.dirname(os.path.abspath(history_dir)), "brokers.yaml")
    
    # Fallback to brokers.example.yaml if brokers.yaml doesn't exist
    if not os.path.exists(yaml_path):
        example_path = os.path.join(os.path.dirname(os.path.abspath(history_dir)), "brokers.example.yaml")
        if os.path.exists(example_path):
            yaml_path = example_path
            
    if os.path.exists(yaml_path):
        try:
            with open(yaml_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                return data.get('trade_files', {})
        except Exception as e:
            logger.warning(f"Erro ao ler {yaml_path}: {e}")
            
    # Fallback predefinido caso arquivo não exista
    return {"trades": "Binance", "tradis": "Second"}

def infer_broker(filename: str, mapping: dict) -> str:
    """Infere a corretora baseado no nome do arquivo."""
    basename = os.path.basename(filename).lower()
    for key, broker_name in mapping.items():
        if basename.startswith(key.lower()):
            return broker_name
    return "Binance"
