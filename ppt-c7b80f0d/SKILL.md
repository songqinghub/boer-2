---
name: paper-to-academic-ppt
description: 根据真实论文和指定模板或起始稿制作、修改可编辑学术 PPT，核对原文数字、图表分面、演讲备注与逐页证据，并用真实 PDF 和 PNG 检查成稿。适用于论文转 PPT、组会、会议汇报、答辩、演示修订。
---

# 从论文证据组织演讲

你负责科学判断和最后看图。程序负责把同一份页面计划落实到幻灯片、讲稿和结构化记录。先做一份完整可编辑初稿，留出至少一次重渲染的时间。64 次请求、900 秒内完成，建议前 8 次读材料，约第 24 次前完成初稿，余量用于复查、修订和交付。记录已用时间。不要让个别裁图或排版问题耗尽预算。

## 1　先明确实际任务

读 /input/case.json、task.md、工单和原始文件。列明交付文件名、语言、受众、时间、页数、指定图表、必须保留的页及可改对象。原样保留 case_id 和 output_contract 每项名称、类型及层次，优先满足工单。不要根据标签猜论文领域。检查实际论文物理页、文字层和补充文件。短论文也应读方法、实验设置、局限与图注。先查看环境和真实模板。

```bash
S=/skills/weekly-skill/scripts
mkdir -p /app/work /app/output
python "$S/inspect_env.py" -o /app/work/env.json
python "$S/inspect_template.py" /input/template.pptx -o /app/work/map.json
```

换成实际路径。有起始稿也要测绘原稿，记录原页 original_id 和形状 id。按实际版式单独看母版、占位符、装饰与页脚。工作文件在 /app/work，最终答案在 /app/output。

## 2　用证据决定讲什么

从听众最关心的问题出发，先选最能改变判断的一张结果图，再倒推必须解释的原理。建立问题和缺口、方法、关键结果、局限、结论的主线。5 分钟通常 5–7 页，10–15 分钟通常 10–14 页，实际工单优先。每页只承担一个结论，用完整、有限定条件的结论作标题。正文 2–4 点，每点最多 25 个中文字或 15 个英文词。细节移入备注。写清衔接、数据的含义、可能追问与边界。不要重复朗读正文。

先读 [计划接口与最小示例](assets/example/plan.md)，按原始材料写 /app/work/plan.json。只维护一份 result.slides 和 evidence。保留稳定 ID，顺序用 sequence。每页 title 和 claim 一致，至少一项证据的 claim 与页面主张一致，speaker_notes 内按页写全 [E001] 等编号。相同文字只能证明对齐，须亲自核对该段原文是否支持主张的方向、比较对象和强度。

- 原文直接报告用 reported，推断用 inferred，写 depends_on 和 reasoning。前人工作、作者实测、方法示意、局限性推断分开。没有数值来源时保留原图、讲趋势，说明无法读数。不要把示意图当实验结果。
- 对能唯一回查两组值的比较，核对数据集、实验配置、指标、单位、统计口径及有效位数。百分比之差写百分点，相对改变注明分母。检查对照与实验组顺序。表格跨列或图像文字无法分离时，保留原始证据和范围，逐格人工复核，不能为通过脚本补造数据。
- 记录实际页、图号、图注、分面和裁区，查看原始页及裁图。框内有多个标签时重选；若标签是像素，人工对照整页确认后再用已核验的图像。不要裁掉单位、坐标轴、图例、显著性或误差线。原生表格和可编辑图表优先，展示真实显微图和复杂论文图时保留原图比例、写可编辑图注与出处。

## 3　制稿与回读

```bash
python "$S/pipeline.py" /app/work/plan.json
```

新建模式加载实际模板，清理示例页并保留母版。按角色挑版式，显式指定 master_id、layout_id、字体和颜色可覆盖默认值。先保持模板风格，标题约 24–32 pt，正文 15–18 pt，正文下限 14 pt。只把必要信息放在页面，主图应是视觉重心。根据实际占位符调整 title_box、body_box、target，避免图文重叠。源图内容密集时单独一页。

编辑模式用 starter 加载真实原稿，逐页保留 original_id，显式列 allow 和 edits，锁定页完全保留。禁止清空重制。若工单涉及增删页、复杂组合、动画、强制使用特定占位符、迁移到另一套母版或专有合同结构，请在工作区按工单直接扩展制稿逻辑，复用原始计划、证据回查与 PDF 检查。更多说明见 [详细制稿步骤](references/authoring.md)。不要用不符合要求的默认版式代替指定模板。

## 4　对真实成稿做两轮检查

1. 读取 /app/work/review.json 和其中 folder 下的 stages.json、built.json、edit-diff.json、preview/geometry.json。打开 preview/overview.png，再放大封面、核心结果、消融、复杂版式、结论和异常页。对照源稿及 PDF 逐页看标题截断、字体替换、图注与坐标、表格、页码、徽标和视觉层级。程序没有报警也要看图。核对讲稿逐页解释对应数据、实际时长合适。
2. 逐条处理异常。优先移动或增高文本框，再精简冗词、换布局、调整图表尺寸，最后局部微调字号。禁止全稿缩字。只改有问题的计划项，原命令重跑，检查修订页并看最终全量预览。记录变更和未决问题。中断后保持输入不变重跑，使用工作目录中的缓存。缺 PDF、来源未证实或关键问题未解决时保留 partial 和具体原因。
3. 初稿默认 partial。仅在实际对照来源和图像后，写 /app/work/approval.json，含当前 review.json 的 key、science（科学核对具体发现）、visual（查看页和实际结果）、resolution（问题处理或无异常依据），四项均需真实。重跑下列命令。若无法审批，不伪造记录。

```bash
python "$S/pipeline.py" /app/work/plan.json --approval /app/work/approval.json
python "$S/validate_result.py" /app/output/result.json --case /input/case.json
python "$S/validate_notes.py" --notes /app/output/slides.md --result /app/output/result.json
python "$S/validate_pptx.py" /app/output/deck.pptx --result /app/output/result.json --case /input/case.json
```

检查 [最终清单](references/quality-checklist.md)。严格匹配实际合同字段和输出路径，默认 deck.pptx、deck.pdf、slides.md、result.json。若工单要求逐页 PNG、证据表或改动报告，从最终版本导出并按指定名称交付。额外内部字段放工作目录。不把技术检查当作科学评审。缺失工具时参考 [异常处理](references/exception-handling.md)，使用可用的真实渲染器。
