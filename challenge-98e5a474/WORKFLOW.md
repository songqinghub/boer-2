# 科研示意图执行手册

先用 [事实接口](FACTS.md) 编写独立清单。下文六个合成规格展示旧接口，严格模式要额外给出 ledger。CSV 引用还须注明 unit。

## 环境与示例

从 Skill 目录运行命令。默认入口需要 Python 3.10+、Matplotlib 3.6+、Pillow、lxml、PyMuPDF。SVG 导出依次尝试 Inkscape、CairoSVG、MuPDF。Poppler 的 pdftotext、pdftoppm、pdffonts 分别用于快速 PDF 取证、预览和字体检查。EPS 需要 pdftops。默认入口可离线运行。面向目标语言准备系统字体，按最终 PNG/PDF 核验实际字形。旧端口检查才需要 Playwright 和 Chromium。

```sh
python -m pip install "matplotlib>=3.6" Pillow lxml PyMuPDF
python benchmarks/run_bench.py --prepare schematic-samples
python run.py schematic-samples/mechanism/spec.json
python run.py schematic-samples/chart/spec.json
python run.py schematic-samples/revision/spec.json
python run.py schematic-samples/sync/spec.json
```

示例把材料、可原样运行的 spec.json 和 gold.json 写到每个案例目录。完整机制图规格在 [mechanism.json](benchmarks/cases/mechanism.json)，含反馈与分组。完整 [chart.json](benchmarks/cases/chart.json) 含行条件、误差列和两个系列。编辑模式见 [revision.json](benchmarks/cases/revision.json) 的 marker 与柱高操作和 [sync.json](benchmarks/cases/sync.json) 的源表分段、计数联动。这些规格均由上面的命令原样运行。

## 规格参考

| 字段 | 写法 |
| --- | --- |
| case、inputs、deliver_to | 默认 /input/case.json、/input、/app/output。相对路径以 spec 所在目录为准。材料内的 file、csv、original 以 inputs 为根。 |
| mode、stem、status | diagram、chart、edit 三选一；输出主文件默认名 figure；初稿 partial，核对完 complete。 |
| source | `{"file":"paper.pdf","page":2,"quote":"原文"}`、`{"file":"data/rates.csv","record":3,"column":"flow","quote":"11"}`、`{"file":"workorder.json","pointer":"/edits/0/label","quote":"Flow"}`。PDF 物理页和表头后的 CSV 记录均从 1 开始。 |
| entities、relations、groups | 稳定 ID、实际字样与来源。关系声明 from、to、type，标签可选。分组 members 可用实体或子组 ID。仅有分组时按包含关系渲染。 |
| layout | auto 横向分层；rows 纵向；或给每个实体 `"id": [x,y]` 的 0–1 坐标。无向边不声明反馈。 |
| series | id、csv、x、y、label 和 source 必填。kind 取 line 或 scatter；where 是列与值的映射；error 填非负纵向误差列。标签和轴名称按材料保留单位。 |
| original、protected、edits | 原始 SVG。protected 写必须保持的真实 ID。edits 给 id、field、old、new、source；文本定位到叶子 text 或 tspan。bar 给 old.y、old.height 及 bar.ticks、bar.value、bar.baseline，刻度为两组数值及原图纵坐标。 |
| table_sync | 给 csv 和 mapping。mapping 含 columns（键、值、单位）、unit、basis、targets、bands 和可选 where/protected。targets 的每个键可绑定多组形状与文字。按唯一行键计数。分段包含下界，最后一段开放。 |
| export | formats 支持 svg、pdf、png、tiff、eps；dpi 默认 300；width_mm 用实际物理宽度。总会交付可编辑 SVG 和核对用 PNG。 |
| title、journal、font、notes | 可选的标题、期刊名、首选字体和成品说明。期刊预设来源见 resources，实际工单优先。 |
| uncertain、fields | `{"item":"r5","category":"undeterminable","note":"原文未标方向"}`；类别也可为 missing_source 或 execution_failed。fields 可填原合同指定的额外字段和类型。 |

## 从摘要到交付

- `located` 表示在指定位置找到引用。review 表示原定位或片段需要复核；如果出了候选 PDF 页码，先看原页，再改 spec。
- `UNFILLED` 表示合同要求的专用字段需要显式填写。补入 fields，使用合同声明的类型。无类型的缺项可先生成 partial。
- `compliance` 读的是实际尺寸、像素、字体与颜色。缺工具时报告 unavailable。检查 export-check.json 的 observed、expected 和 pass。
- `evidence-ledger.json` 映射主张到出图 ID，`topology-readback.json` 记录实际关系和图例。返修时另有 edit-log、保护检查及 table-sync 报告。
- 看一遍交付 PNG，核对方向、记号、空间关系、文字、值、单位与保护区。成图出现错误时改同一 spec。重新生成失败时保留上一轮交付。

## 常见错误

1. 校验一次报出多个路径。检查 ID 唯一、关系端点、来源定位和导出参数。
2. 拓扑有环时，只将原文确证的回路标成 feedback。组框包住非成员时改 rows 或手工坐标。
3. CSV 无记录或转换失败时核对 where、表头、误差列和单位。数值变更后重新跑统一入口。
4. 编辑目标缺失、old 不符或位于保护组时，检查原 SVG 叶子 ID、属性值和所属组。
5. 真实字体检查失败时按工单选择可用字体，复查目标格式和字形。EPS 生成失败时检查 pdftops。
6. 合同字段类型报错时检查 case.json，与 fields 中写入的实际类型逐项比对。

## 附录：旧入口

以下工具沿用独立规格，供特殊任务和手工回退使用。可运行 `python 脚本.py --help` 查看参数。

```sh
python case_brief.py INPUT WORK/brief.json --find "Figure 2" --page-preview paper.pdf 2
python figure.py diagram.json WORK
python layers.py graph.json WORK
python hierarchy.py structure.json WORK
python source_edit.py original.svg edits.json WORK/revised.svg
python svg_edit.py original.svg simple-edits.json WORK/revised.svg
python table_sync_plan.py original.svg INPUT/rates.csv mapping.json
python relations.py WORK/revised.svg topology.json WORK/topology-check.json
python ports_audit.py WORK/revised.svg ports.json WORK/ports-check.json
python evidence.py INPUT claims.json WORK/revised.svg WORK/evidence-check.json
python svg_proof.py WORK/revised.svg WORK --dpi 300 --before original.svg --protect keep
python verify.py INPUT/case.json OUTPUT --draft WORK/result-draft.json
```

- figure 使用 nodes（id、label、source、xy，可选 wh）和 edges（id、from、to、type、source）。layers 从 DAG 推导坐标，反馈单独走线。hierarchy 使用 root/members；嵌套成员声明 membership_source。
- source_edit 接受含 protected、edits 的对象。旧 edits 的 source 和 reason 是字符串。bar 用线性纵轴刻度重算。svg_edit 接受简化操作数组。
- table_sync_plan 输出编辑计划；source_edit 执行再用 evidence 回读。evidence 的 claims 声明 id、source 和 target，target.id 指实际图元，target.text 可核对具体显示值。也支持差值、比例和百分点回算。
- ports_audit 用 Chromium 把实际端点和比例 anchor 映射到根画布；marker 的实际尖端仍用目标格式的预览确认。复杂外部 SVG 可按需用旧 svg_proof。
- verify 支持原合同、输出根和可选报告位置参数。--draft 后跟 JSON 文件路径；先复制同版本的主稿、导出和报告，再运行验证。

