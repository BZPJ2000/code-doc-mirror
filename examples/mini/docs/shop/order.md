# order.py

> 路径：shop/order.py
> 关键词：订单，状态机，流转
> 核对：2026-12-13 @ HEAD
> 验证：cd mini && python -c "from shop import create, transit; o = create([{'price': 10, 'count': 1}]); transit(o, 'paid'); assert o['status'] == 'paid'"
> 覆盖：2026-12-13

## 做什么

创建订单，并按固定状态图推进状态。非法流转直接抛错。

## 在链路里的位置

上游是外部调用方，下游调 `pricing.total_price` 算金额。

## 输入输出契约

- 输入：商品列表与可选折扣率
- 输出：含 `items`、`status`、`amount` 的字典
- 空列表抛 `ValueError`；非法流转抛 `ValueError`

## 为什么这么写

状态图放在 `ALLOWED` 字典里而不是写成 if 链，是为了让「有哪些合法跳转」集中在一处可读。新增状态只需要改这个字典。

`create` 直接返回字典而不建类，因为示例要保持最小。真实项目应该换成带类型的数据类。

## 不能碰的地方

`ALLOWED` 是唯一的状态合法性来源，别处不要重复判断状态。

`transit` 直接改传入的字典，是原地修改，调用方必须知道这一点。

## 已知坑

暂无。
