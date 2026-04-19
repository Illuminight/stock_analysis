"""
Constantes globais de domínio (regras de negócio puras).
"""
from decimal import Decimal

# ─── Ativos e Classificações ───────────────────────────────────────────────────

STABLECOINS = frozenset({'USDT', 'USDC', 'BUSD', 'FDUSD', 'DAI'})
FIAT_CURRENCIES = frozenset({'BRL', 'USD'})
FIAT_AND_STABLECOINS = FIAT_CURRENCIES | STABLECOINS

# Moedas que NÃO rastreamos como quote em cross-pair (sem dados de depósito/saque)
# Apenas USD fica excluído (BRL agora é rastreado a pedido do usuário)
EXCLUDED_QUOTE_ASSETS = frozenset({'USD'})

# Quotes conhecidas para split de symbol (ex: BTCUSDT → BTC + USDT)
# Ordenação por tamanho decrescente garante match correto (USDT antes de USD, etc.)
KNOWN_QUOTES = ['USDT', 'USDC', 'BUSD', 'FDUSD', 'BRL', 'BTC', 'ETH', 'BNB', 'DAI']
KNOWN_QUOTES.sort(key=len, reverse=True)  # Longest first

# ─── Precisão Numérica ────────────────────────────────────────────────────────

EPSILON = Decimal('1E-8')  # Threshold para considerar zero (0.00000001)
ZERO = Decimal('0')

# ─── Regras de Cluster de Lucro/Prejuízo ─────────────────────────────────────
# Threshold para separar Lucro/Prejuízo "Baixo" de "Alto".
CLUSTER_THRESHOLD_FACTOR = 2.0
