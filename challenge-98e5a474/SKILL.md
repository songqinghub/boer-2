---
name: scientific-schematic
description: Create or locally edit layered scientific diagrams, processes, containment figures and CSV charts from the supplied evidence. Check relation meaning, geometry, protected objects, editable SVG and real PDF/PNG delivery.
---

# 从原始证据到可编辑图稿

先读任务书、case.json、原文、图注和原始图层。以实际工单决定图形、字段和输出名称。不要用领域标签推测材料。脚本在本目录，进入安装目录后运行，工作文件放在 /app/work。

1. 用 `python case_brief.py /input /app/work/brief.json --find "工单关键词"` 定位记录。需要看 PDF 原图时加 `--page-preview 文件.pdf 物理页号`。先列必须表达、禁止推断、需要保护、待确认的项目。
2. **先冻结事实再画图。** 独立写 /app/work/facts.json，每项保留原句、定位、方向与条件。对照原文核查未列入的关系及数值。不要用生成图反推事实清单。字段与示例见 [事实接口](FACTS.md) 和 [可执行示例](ledger_example.py)。
3. 写 /app/work/spec.json，设 ledger 为 facts.json，status 先填 partial。图元按 fact_id 引用事实，省略重复的 source。原合同专有字段填入 fields。按工单选 diagram、edit 或 chart，详见 [执行手册](WORKFLOW.md)。空间结构有科学意义时按实际几何给坐标。修改原图必须以原始 SVG 为底稿，锁定非目标区，逐项写旧值、新值和依据。禁止整幅重画代替局部编辑。
4. 运行 `python run.py /app/work/spec.json`。查看 fact-audit.json、export-check.json 和从最终 PDF 生成的 PNG。核实每条边的两端、正负作用、条件、文字遮挡、图例颜色、数值、单位、保护区和实际尺寸。失败时看规格旁最新 proof-* 中的报告。修正真正的错误，保留无法判断的内容，禁止删除必画项来消除警告。
5. 回查 case_id 和原合同全部字段、证据定位与修改记录。缺材料、无法判断、执行失败分别放进 uncertain。完成复核后设 complete 并重跑，将同版实物和 result.json 交付 /app/output。手工操作后须重新验证实际文件，不能沿用旧报告。

建议预留最后三分之一时间核验，普通提示不循环重试。脚本不请求模型。执行者按实际运行记录填写 agent_requests，未知时留空。总限 64 次模型请求、900 秒、每次 16,384 token。遇到异常保留最近已核验的部分结果并如实说明。