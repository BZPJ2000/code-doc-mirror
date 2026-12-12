"""订单价格计算。"""

BASE_FEE = 5.0
FREE_SHIPPING_THRESHOLD = 99.0
SHIPPING_FEE = 8.0


def subtotal(items):
    return sum(item["price"] * item["count"] for item in items)


def discount(total, coupon_rate=0.0):
    if total <= 0:
        return 0.0
    rate = min(max(coupon_rate, 0.0), 0.5)
    return round(total * rate, 2)


def shipping(total):
    if total <= 0:
        return 0.0
    return 0.0 if total >= FREE_SHIPPING_THRESHOLD else SHIPPING_FEE


def total_price(items, coupon_rate=0.0):
    base = subtotal(items)
    paid = base - discount(base, coupon_rate)
    return round(paid + shipping(base) + BASE_FEE, 2)
