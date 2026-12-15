# 自编示意

先读 record.md 与 signal.csv 全文。问题是比较两片滤片，同一光源为必要条件，每片仅一次，不能绘制误差或推断总体效应。ga.json 把比较范围放在结果板底部，两个读数直接标在可编辑条上。命令假设已按入口设置 G、K、W。

```bash
D="$K/example"
python3 "$G" run --spec "$D/ga.json" --source-data "$D/signal.csv" --category-col filter --value-col voltage_mV --work-dir "$W/demo" --outdir "$W/first" --name demo
python3 "$G" run --mode edit --input-svg "$W/first/demo.svg" --ops "$D/ops.json" --work-dir "$W/change" --outdir "$W/second" --name demo
```

打开两版 demo.svg、demo.pdf 和 demo.png。按 provenance_map.json 找 node-light，核查 change_log.json 仅将文字改为“暗室 · 同一光源”。检查 data-reading-bar-1 和 -2 仍为 6 与 9 mV。若示意源表订正，复制示意到工作区，修改表、items 数值、unit 和 source_ref 的证据，必要时修改列名与摘要。重新执行第一条命令指向修正版和新目录，再按需重施修改。查 export_audit.json 和实际图件。示意没有用户合同，正式交付按入口另组装 result。
