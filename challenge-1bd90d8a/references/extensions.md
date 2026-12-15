# 条件式制图与复核 · 1.1.0

只用与当前任务和证据有关的路径。普通单图可以沿用原有 D、J、S。下面各项都由运行者按任务选择，运行者先确认实体、表头、单位、样本量、列含义和授权，再交给程序展开。示例数据是合成练习，不能移作新任务的事实。

## 有结构化表时减少手写

**选择阶段。** 先读取原件，按 examples/selection.json 的层次自己写 selection.json。根为 case_id、sources、tables。源路径建议绝对路径，相对路径始终相对当前工作目录。源包含 source_id、path、kind，额外证据文本可列为 txt。表与 data.md 一致，CSV 记录行或 XLSX 物理行用正整数 source_row，rows 只写行号与稳定 row_id。列加 source_header 逐字标题、dtype 为 number 或 text。逐一选择需冻结的行，包含计划行、未画列与缺测点。XLSX 多表优先显式填写 sheet、header_row。没有可靠表头、需处理非空缺测码或显示值有争议时，回到 data.md 的完整冻结流程，不自动补齐。

```bash
P="$K/scripts/prepare.py"
python "$P" freeze --selection "$W/selection.json" --data "$D"
```

检查实际 D 和源哈希。只有空白按缺失，真实 0 保留，数值精度丢失、非有限或错误表头拒绝。先读 choice.md，再决定图形。

**编码阶段。** 以 examples/encoding.json 为语法例，自己写 plan.json，包括 style、scales、series、uncertainties。每个系列沿用 data.md 定义，加 mark_type 与 axes（例如 {"x":"X","y":"Y"}），每个键指到实际 scale_id。热格再填 color_field 和 axes.color。误差仍由 error 显式声明。row_ids 只列绘制的有效行并指定顺序。确认语义之后执行以下命令。

```bash
python "$P" encode --data "$D" --plan "$W/plan.json" --mapping "$J" --style "$S"
```

此命令将所选通道复制到映射，展开定位、图例、预期和双向索引，再成对保存 J、S。原文数值不会重新估计。仍须执行入口中的 M、回源、构建、重画、设计与终审。只对新版本用新路径，既有图表编辑继续沿用原 ID 和修订检查。不得用 prepare 覆盖原件。

## 条件与表示

- **主体有明确文字证据。** 有可定位的 UTF-8 单行定义时，可在系列上增加 identity。先从原件填写 source_id、line（从1起）、quote（原行中包含源表头和主体的原句）、subject、field、label。field 对应 y_field，label 对应最终核定的图例全文，subject 须出现在两处，列上要有 source_header。M 带核哈希开关及 audit-source 回查真实引文，后者还核实际表头。它能查出冻结后的漂移，不能证明首次翻译、配对、统计解释正确。引文不具备这些条件时用 source_map 和人工对照，不能伪造引文。
- **有明确时序计划。** 对 numeric x 的 line 或 area，在系列中声明 sampling。table_id、field 指向已冻结的计划表与时间列，row_ids 是该系列的计划行，observations 是该系列的全部实测记录 ID，含空值行。不同处理分组要各自选行，计划单位与实测单位相同。实测表本身逐时列全且空白可确认缺测时可兼作计划。按时间升序填系列 row_ids。程序拒绝重复、越计划、单位矛盾和错误次序。整行未出现为 absent_row，已记录而 y 空为 missing_cell。两者均中断相邻线和面积，保留实测点，报告 gaps 并显示缺口说明。示例说明使用系列 ID 和英文 Gaps，请选可辨识的 ID，并确认合同允许。过密时按系列分面。无计划不得推定等间距，不确定能否连线时保留独立点。
- **长文字。** 在 S 中按需设置正数 tick_wrap（仅 x 类别）或 legend_wrap（单项文字宽度），单位为画布坐标。换行仍是可编辑 text，按顺序拼接可复原原串。核标签、图例与绘图区间距。增大画布或调整 range 留白，不删限定词。
- **热格。** 两条 categorical 轴加一条 axis=color、type=linear 的尺度。色尺度须填独立 label_svg_id、含单位的 label、domain、range、source_locators 和 colorbar=true。每格必须有 color 映射。为右边渐变条、数字及单位预留约140坐标单位，按真实字宽再调整。色标从下至上按 domain 顺序，低端到高端对应 S.heatmap_low/high。域外值会饱和，先按证据检查范围并披露。没有色标或标签时不能严格放行。
- **反读。** 数字恢复数量通过后，继续看 issues。误差帽、干、折线端点、面积边界、符号和热格与确定性重画的对应子树单独比对。仅限此程序原生输出，编辑器重写路径或数字格式可能造成字面差异。任意外部原稿走原稿编辑分支。

## 需要合成可编辑多面板时

先逐面板建立同 case_id 的 D/J/S，分别完成入口中的 M、回源、严格构建、重画与终审。各子图完成后，用下列方式把**审核过的输入对象**写到 spec，不需要预制 SVG 作为输入。各子目录文件名按实改写。

```python
import json
from pathlib import Path
def panel(pid, folder):
    def read(name):
        return json.loads((Path(folder)/name).read_text('utf8'))
    return dict(panel_id=pid,data=read('chart_data.json'),mapping=read('mapping.json'),style=read('style.json'))
# 根据真实工作单和文件路径设置 case_id、title、columns、share、panel_list
spec=dict(case_id=case_id,title=title,columns=columns,share=share,panels=panel_list)
Path('spec.json').write_text(json.dumps(spec,ensure_ascii=False,allow_nan=False),encoding='utf8')
```

panel_list 例如 [panel('A','left'),panel('B','right')]。每个子图 style.title 写清面板字母和主题。顶层 title 是可访问说明。columns 为实际列数，gap 默认16。share 明确填写要比较的轴名数组，例如 ["y"]，不比较时写 []。各面板同宽高、背景、字体与字号，绘图区 range 对齐，共享轴还核类型、单位、轴题、数域及类别顺序。相同系列 ID 必须是同主体、同样式，不同文件用不同 source_id。色标共享还需同色端。程序不缩放子图。先确定总画布和 final-scale，字体不达要求回到子图修订。

```bash
python "$C" compose --spec "$W/spec.json" --out-dir "$O/sheet" --stem figure --final-scale "$Q" --export png,pdf --renderer vl-convert
python "$O/sheet/plot_panels.py" compose --spec "$O/sheet/panels.json" --out-dir "$W/redraw" --final-scale "$Q"
```

使用空目标目录，导出依资源调整或省略。核对 figure.svg 两次字节哈希、panel_audit.json、export_checks.json、最终尺寸 PNG 和逐页 PDF。panel_audit 的 cell_to_svg 用 面板|表|行|字段，svg_to_cells 由带前缀的实际 SVG ID 定位子映射。panel_id 前缀隔离 ID 和纹理引用。plot_panels.py 与 panels.json 可移到干净目录单独重画。compose 只读冻结对象，不能替代子图的真实原件审计。单图 A 仅对各子图执行，合版用 compose 内部严格设计、双绘、ID 和引用核验、实际格式校验及独立重画。修改单个面板时先在子图执行授权比对，再按原次序重新合成并核未改子图摘要。不得在输出中混用不同版本。

## 练习
将 examples 中的 samples.csv、schedule.csv、notes.txt、selection.json、encoding.json 复制到空的练习工作目录，进入该目录，令 W 和 O 为当前目录绝对路径，K 指向安装目录，按入口设置 D、J、S、C。执行 freeze 后先核读 D，再用 encoding.json 代替 plan.json 执行 encode，最后按入口制图。预期 11 个实测点、22 个数值链接、6 段线。4 h 两个通道均无记录，8 h 仅 A 空白。
