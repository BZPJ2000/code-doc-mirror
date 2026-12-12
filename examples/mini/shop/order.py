"""订单创建与状态流转。"""

from . import pricing

STATUS_NEW = "new"
STATUS_PAID = "paid"
STATUS_SHIPPED = "shipped"
STATUS_CLOSED = "closed"

ALLOWED = {
    STATUS_NEW: {STATUS_PAID, STATUS_CLOSED},
    STATUS_PAID: {STATUS_SHIPPED, STATUS_CLOSED},
    STATUS_SHIPPED: {STATUS_CLOSED},
    STATUS_CLOSED: set(),
}


def create(items, coupon_rate=0.0):
    if not items:
        raise ValueError("订单不能为空")
    return {
        "items": list(items),
        "status": STATUS_NEW,
        "amount": pricing.total_price(items, coupon_rate),
    }


def transit(order, target):
    if target not in ALLOWED[order["status"]]:
        raise ValueError(f"不能从 {order['status']} 到 {target}")
    order["status"] = target
    return order
