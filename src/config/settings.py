"""
Application Settings — lidas de variáveis de ambiente via .env

Nunca coloque API keys aqui diretamente.
Use o arquivo .env (nunca commitado) ou variáveis de ambiente do sistema.
"""
import json
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Configurações da aplicação carregadas do ambiente / .env.

    Para configurar, copie .env.example para .env e preencha os valores.
    """

    # ── Binance API ──────────────────────────────────────────────────────────
    binance_api_key: str = ""
    binance_api_secret: str = ""

    # ── Processamento ────────────────────────────────────────────────────────
    fallback_usdtbrl: float = 5.80
    step_default: float = 5000.0

    # ── Flask ────────────────────────────────────────────────────────────────
    flask_env: str = "development"
    flask_debug: bool = True
    flask_port: int = 5000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def has_api_credentials(self) -> bool:
        """Retorna True se as credenciais da API estão configuradas."""
        return bool(self.binance_api_key and self.binance_api_secret)


def _load_runtime_config(config_path: Path | None = None) -> dict:
    """
    Carrega configurações de runtime do config.json (step, price_targets, etc).
    Estas configs SÃO salvas no disco mas NÃO contêm segredos.
    """
    if config_path is None:
        config_path = Path(__file__).parent.parent.parent / "config.json"

    if not config_path.exists():
        return {}

    try:
        with open(config_path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_runtime_config(data: dict, config_path: Path | None = None) -> None:
    """Salva configurações de runtime no config.json."""
    if config_path is None:
        config_path = Path(__file__).parent.parent.parent / "config.json"

    config_path.parent.mkdir(parents=True, exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def get_config(key: str, default=None):
    """Obtém um valor do config.json de runtime."""
    data = _load_runtime_config()
    return data.get(key, default)


def save_config(key: str, value) -> None:
    """Salva/atualiza um valor no config.json de runtime."""
    data = _load_runtime_config()
    data[key] = value
    _save_runtime_config(data)


# Instância global de Settings (carregada uma vez)
settings = Settings()
