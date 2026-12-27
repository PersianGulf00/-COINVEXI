from decimal import Decimal, ROUND_DOWN

def round_to_thousand(value):
    """Truncate rial amounts to full thousands (e.g. 3,800,456 -> 3,800,000)."""
    return int(Decimal(str(value)).quantize(Decimal('1E3'),rounding=ROUND_DOWN))

def selling_price(product):
    base=product.get('override') if product.get('override') is not None else product.get('price',0)
    return round_to_thousand(float(base or 0)*(1+float(product.get('markup') or 0)/100))
