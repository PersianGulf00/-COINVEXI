from decimal import Decimal, ROUND_HALF_UP

def round_to_ten(value):
    """Round rial prices to the nearest 10; the ones digit is always zero."""
    return int(Decimal(str(value)).quantize(Decimal('1E1'),rounding=ROUND_HALF_UP))

def selling_price(product):
    base=product.get('override') if product.get('override') is not None else product.get('price',0)
    return round_to_ten(float(base or 0)*(1+float(product.get('markup') or 0)/100))
