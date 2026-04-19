"""
Flask Application Factory.

Uso:
    from src.web.app import create_app
    app = create_app()

Nota: Esta é a implementação mínima do M01 (scaffold).
A implementação completa será feita no Módulo 7 (feat/M07-flask-api-granular).
"""
from flask import Flask


def create_app() -> Flask:
    """
    Cria e configura a aplicação Flask.

    Padrão Factory Method — permite criar múltiplas instâncias para testes.
    """
    app = Flask(__name__, static_folder="../../frontend", template_folder="../../frontend")

    # ── Health check endpoint (disponível desde M01) ──────────────────────
    @app.get("/health")
    def health():
        return {"status": "ok", "version": "4.0.0"}

    return app
