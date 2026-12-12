# mini

> 核对：2026-12-13 @ HEAD

## 一句话

一个卖东西的最小示例，用来演示镜像文档树的结构。

## 分几大块

| 块 | 负责 | 入口文档 |
|---|---|---|
| shop | 下单与算钱 | [shop/README.md](shop/README.md) |

## 一次完整运行怎么走

1. 调用 `shop.create` 传入商品列表
2. 由 `pricing.total_price` 算出应付金额
3. 之后用 `shop.transit` 推订单状态

## 怎么跑起来

```bash
cd mini && python -c "from shop import create; print(create([{'price': 30, 'count': 2}]))"
```

## 怎么验证没坏

```bash
cd mini && python -c "from shop import create; assert create([{'price': 30, 'count': 2}])['amount'] == 73.0"
```

## 术语

- `coupon_rate`：折扣率，0 到 0.5，超出范围会被夹到边界
- `BASE_FEE`：每单固定服务费

## 被排除的目录

无。
