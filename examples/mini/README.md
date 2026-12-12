# mini

最小示例：一个只有三个代码文件的小项目，展示镜像文档树长什么样。

```text
mini/
├─ shop/
│  ├─ __init__.py         不足二十行，不单独建档
│  ├─ order.py            → docs/shop/order.md
│  └─ pricing.py          → docs/shop/pricing.md
└─ docs/
   ├─ MAP.md              根地图
   └─ shop/
      ├─ README.md        目录索引
      ├─ order.md
      └─ pricing.md
```

校验：

```bash
python ../../scripts/check_docs.py --root .
```
