# 离线验证

运行 `python benchmarks/run_bench.py`。本次 Windows 环境使用 Python、MuPDF、Poppler。六个合成案例均通过结构与实物检查。图表、汇合、控制反馈、嵌套、局部返修、表格同步各验证一次。汇合图故意提供错误页码，旧接口保留一条 review 提示。另查字段缺失、回滚、真实 TIFF 和 EPS、CJK 回读。字体回退可能产生缺字提示，需要核实最终图形。

严格模式另用 `python ledger_example.py demo` 和 `python run.py demo/spec.json` 运行；移除一条必画边后，检查应阻止覆盖上次交付。示例均非官方案例。