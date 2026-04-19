from decimal import Decimal

def safe_divide(numerator: Decimal | float, denominator: Decimal | float) -> Decimal:
    """Realiza divisão segura, retornando Decimal('0') se denominador for zero."""
    num = Decimal(str(numerator)) if not isinstance(numerator, Decimal) else numerator
    den = Decimal(str(denominator)) if not isinstance(denominator, Decimal) else denominator
    if den == Decimal('0'):
        return Decimal('0')
    return num / den
