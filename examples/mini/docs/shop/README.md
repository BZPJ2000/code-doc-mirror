# shop

> 关键词：订单，价格，状态机
> 核对：2026-12-13 @ HEAD

## 负责什么

下单、算钱、推状态。不负责库存和支付。

## 文件

| 文件 | 负责 | 文档 |
|---|---|---|
| [order.py](../../shop/order.py) | 订单创建与状态流转 | [order.md](order.md) |
| [pricing.py](../../shop/pricing.py) | 价格计算 | [pricing.md](pricing.md) |
| `__init__.py` | 对外导出 `create` 与 `transit` | 见本节 |

## 执行顺序

1. `create` 校验入参
2. `pricing.total_price` 算金额
3. `transit` 推进状态

## 对外边界

- 输入：商品字典，含 `price` 与 `count`
- 输出：订单字典，含 `items`、`status`、`amount`

## 换实现要动哪里

换价格规则只动 `pricing.py`；换状态图只动 `order.py` 的 `ALLOWED`。
