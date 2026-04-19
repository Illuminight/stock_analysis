"""
run.py — Entrypoint da aplicação web.

Uso:
    python run.py
    python run.py --port 8080

O servidor Flask é iniciado e fica disponível em http://localhost:5000 (padrão).
"""
import argparse
import sys

from src.config.settings import settings
from src.web.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Binance Processor v4 — Web Server")
    parser.add_argument("--port", type=int, default=settings.flask_port, help="Port to listen on")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--debug", action="store_true", default=settings.flask_debug)
    args = parser.parse_args()

    app = create_app()

    print()
    print("=" * 55)
    print("  🚀 Binance Processor v4")
    print("=" * 55)
    print(f"  URL:   http://127.0.0.1:{args.port}")
    print(f"  Debug: {args.debug}")
    print(f"  API:   {'✅ Configurada' if settings.has_api_credentials else '⚠️  Não configurada (.env)'}")
    print("=" * 55)
    print()

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
