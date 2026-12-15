# 工具手册

将本目录作为 /skills/weekly-skill。下列命令在工作目录执行，D=/skills/weekly-skill/diagram.py，每行均可单独使用。按 SKILL.md 的任务选择操作。相对命令参数相对于调用目录，JSON 为 UTF-8，先建单文件的父目录，用不同目录隔开各次尝试。成功为 0，参数错误通常为 2。非零先读 stderr、报告和新文件时间。旧文件不代表本轮完成。只有 layers 接 draw、tree 接 proof，其余调用自行决定。

## 环境与字体

Python 3.10+，Matplotlib 3.6+。安装者可在运行前用离线轮包执行如下命令，Poppler 的 pdftoppm、pdftotext、pdfinfo 和可选 Inkscape 放在 PATH。CairoSVG 需要系统 Cairo。浏览器按 Playwright 配套 Chromium、PATH 中 chromium、chromium-browser、google-chrome、最后 Chrome 通道的顺序选。提前供应浏览器，工单内不联网安装。实测 Python 3.11.7、Matplotlib 3.10.6、lxml 4.9.3、Pillow 11.3、PyMuPDF 1.27.1、python-pptx 1.0.2、Playwright 1.55 与 Chrome、Poppler 26.09。缺浏览器影响 ports 和无 Inkscape 的复杂导出，缺 lxml 影响局改，缺 python-pptx 影响演示稿回查。清点本身只需标准库，PDF 定位需 PyMuPDF，树量字及栅格核验需 Pillow。

~~~sh
python -m pip install --no-index --find-links /wheels "matplotlib>=3.6" Pillow lxml PyMuPDF python-pptx playwright
D=/skills/weekly-skill/diagram.py
python "$D" --help
python - <<'PY'
from matplotlib.font_manager import findfont,FontProperties
from matplotlib.ft2font import FT2Font
path=findfont(FontProperties(family="DejaVu Sans"),fallback_to_default=False)
print(path,set("Signal ± 5 μm")-set(map(chr,FT2Font(path).get_charmap())))
PY
~~~

替换字体名和实际字串。集合非空须处理缺字。PDF 用 pdffonts 或 PyMuPDF 复查字体与嵌入，检查原尺寸图。引擎间可能发生字体代换和物理尺寸变化。

## inventory 清点

~~~sh
python "$D" inventory /input brief.json --find 'Panel C' --find 'Dose'
~~~

读 case.json，保留 case_id、output_contract。files 按路径给 path、bytes，排除链接。workorder 只展开文件名含 workorder 的 JSON，大小写不限。file、pointer、value 可回查空容器和零基下标，根为空串，~ 与 / 写成 ~0 与 ~1。坏工单中断。删去所有 --find 就不打开 PDF。词去首尾空白、精确去重，拒空。按连续块压空格，忽略大小写，首尾为 ASCII 字母数字时防粘连。pdf_sources 按文件给 pages、pages_without_text、matches，total 计全数，hits 只留前 12 个 page、旋转后 box_display_pt 与 context。页从 1 开始。issue 为 password_required 时需合法解锁，其他解析失败看 next。不做 OCR 或完整数值验证。

## layers / draw

合成示例。note.txt 第 1 行说明相机先校正暗电流，再输出帧。把以下内容存为 scene.json。

~~~json
{"nodes":[{"id":"dark","label":"Dark correction","source":"note.txt L1"},{"id":"frame","label":"Output frame","source":"note.txt L1"}],"edges":[{"id":"step","from":"dark","to":"frame","type":"flow","source":"note.txt L1"}]}
~~~

~~~sh
python "$D" layers scene.json layout
python "$D" draw layout/placed.json revised
~~~

首行得到两列 placed.json 及 figure.svg、figure.pdf、figure.png、evidence.json，映射 dark、frame、step 三项。第二行用于手调坐标后。若原文只列两项，先撤销无据方向。layers 拒空节点表、重号和未知端点，普通边一律按方向建前驱，CycleError 回查原文。最长路定列，按前列父位置分数均值稳定排序。只有明确 feedback:true 的边退出排序，缺 bend 补 0.38，按输入次序分配顶部回线。层数 C、最大行数 M、反馈数 F，顶部预留 m 为 F 非零时 min(0.28,0.08+0.04F)，否则 0。列行从零计，列内 n 项，中心为 ((c+0.5)/C,(1−m)(1−(i+0.5)/n))，wh 为 (0.72/C,0.49(1−m)/M)，回线高 1−m(j+0.5)/F。覆盖原坐标与尺寸，节点按 21 字符包行，不按连字符分词。默认图幅 max(6,2.6C) × max(4,1.6M) 英寸。先保存布局，下游失败仍可能留下该文件。

draw 默认 size [9,5] 英寸、font 为 DejaVu Sans、dpi 220、title 空，legend 为额外左下角说明。Agg 约束布局，SVG 保留文字，PDF 字体类型 42。先三格式再来源表，登记 ID 唯一且 source 非空。坐标原点左下，xy 和 wh 为归一化中心和宽高，默认 wh [0.22,0.13]，不得越界，额外圆角仍可能被裁。可选 fill、fontsize，默认 #e7f1f3 和 11。标签 ID 追加 -label。边在框下层，flow 与 activation 实心三角，inhibition 端括号，association 无头，transport 开箭。bend 为曲率，uncertain 真为虚线，return_y 指定顶端折返高度，相同中心左右错开 0.035。单给 feedback 不会让 draw 布带。label 可搭配 label_xy，否则用中点或回线高度。核实线条是否穿框。

有 series 键即覆盖节点模式。例中 CSV 相对规格文件，必须有 sec、amp、sd 列。

~~~json
{"xlabel":"Time (s)","ylabel":"Current (A)","series":[{"id":"signal","csv":"raw.csv","x":"sec","y":"amp","error":"sd","kind":"line","label":"Sensor","source":"raw.csv all rows"}]}
~~~

逐条保序读取，默认 scatter，line 连圆点，error 可省，纵误差只画灰棒。缺列、无记录、非有限值、负误差、其他 kind 失败。空数组仅出轴，不能交付。核实轴图例与额外说明不重叠。

## tree

~~~sh
python "$D" tree parts.json groups
~~~
~~~json
{"root":{"id":"board","label":"Board","source":"list L1","members":[{"id":"chip","label":"IC","source":"list L2","membership_source":"list L2 in board"}]}}
~~~

非根逐一给隶属依据，ID 唯一无空白，文字与依据非空。组的 columns 为 1 至成员数的整数，默认至多两列，叶忽略此键。可选 fill，顶层可给 title、font、dpi。按 15 px 量显式行，内距 16、间距 12、标题区 16+21×行数，列取最大宽、行取最大高，不拉伸子项。hierarchy.svg 含嵌套平移组，hierarchy-map.json 的 objects 记录 parent、label、source、membership_source、box_viewbox（绝对左上宽高）。自动导出默认 180 dpi，失败仍可查源和映射。非比例含义如需读者直接看到，应加可见说明并重导。

## patch / simple

~~~sh
python "$D" patch original.svg plan.json revision.svg
python "$D" simple original.svg light.json alternate.svg
~~~
~~~json
{"protected":["scale"],"edits":[{"id":"unit","field":"text","old":"ms","new":"s","source":"order §2","reason":"Match recorded unit"}]}
~~~

simple 只用上述 edits 数组。输入输出必须分离。按顺序对当前精确旧值守卫，text 只改无子节点的文字，混排定位叶 tspan。支持 x y transform fill stroke stroke-width d style width height。simple 只检查目标唯一，无保护与日志。patch 全局 ID 唯一，另收 stroke-dasharray marker-start marker-end points cx cy x1 y1 x2 y2，属性省略 old 表示原属性不存在。直接 marker 新值限 none 或现有 marker 的 url(#id)，style 需另查。每项 source、reason 非空，保护子树含注释 C14N 摘要变动即拒。成功另出 revision.edit-log.json，含 source_sha256、edits 的逐步 after、protected 初始摘要。不要绕过拒绝。

线性直立 rect 的专项操作替换一项如下。两组均为数据值及本地 y，baseline 是数据值。两对刻度各维不能相同。先核旧 y、height，再按插值两端取较小 y 与绝对高，10 位有效数字。成稿再读坐标。

~~~json
{"id":"col","old":{"y":"60","height":"40"},"bar":{"ticks":[[0,100],[10,0]],"baseline":0,"value":6},"source":"raw.csv row 1","reason":"Update measured level"}
~~~

## links / ports

~~~sh
python "$D" links layout/figure.svg topology.json relations.json
python "$D" ports final.svg anchors.json distances.json
~~~

topology.json 可将 scene.json 的 nodes 改键为 objects，保留 edges。对象按 id 与 source 登记，可给 label 和 label_id，默认找 id-label，缺失回到本体。各文字段去首尾空白拼空格，预期串不变。边端点必须在声明内。重号中断。报告 elements、issues，观察 svg_tag、observed、observed_markers 及 check_visually，问题写后非零。隐藏文字、未声明边、错误方向和 CSS 不能据此排除。

端口示例只适用于单向 marker 线，不能用于 Matplotlib 箭头轮廓。

~~~json
[{"id":"wire","from":{"id":"boxA","anchor":[1,0.5]},"to":{"id":"boxB","anchor":[0,0.5]},"source":"order diagram","marker":"triangle","tolerance":0.5}]
~~~

非空数组，连接器唯一。比例从本地 bbox 左上算，各在 [0,1]，容差有限非负。离线禁脚本浏览器取计算样式、弧长首尾与独立 CTM，折回根坐标。报告每行 id、source、from、to、ends、distances、marker、issues。起点单头反序，双头或无头距离与标记为空，距离严格超限或标记不合写后非零。无面积、零长度、引用不明或浏览器失败可能不出报告。

## claims

~~~sh
python "$D" claims /input checks.json final.svg review.json
~~~
~~~json
[{"id":"gain","source":{"file":"read.csv","record":2,"column":"amp","quote":"6"},"target":{"id":"change","text":"Gain 50%"},"calculation":{"operation":"relative_percent","value":{"file":"read.csv","record":2,"column":"amp","where":{"mode":"on"},"unit":"A","unit_column":"unit"},"reference":{"file":"read.csv","record":1,"column":"amp","where":{"mode":"off"},"unit":"A","unit_column":"unit"},"places":0,"label_template":"Gain {value}%"}}]
~~~

例假设参照为 4 A。source 必有 file 和 quote，路径在来源根内。优先 JSON pointer（如 /series/0，根为空串，数组不许前导零），再 CSV record 一基数据行及 column，再 PDF page 一基物理页或普通全文。换源后重启命令以清缓存。目标用 SVG id 或 PPTX page 与可选顶层 shape_id，包含组、表和图表。text 可省，存在不保证显示。NFC、空白归一、大小写敏感、字面子串，不截取带符号、分组、小数和指数数字。普通引文不转换负号。

可选 calculation 的两项给相同非空 unit 及标量位置，JSON 可加 unit_pointer，CSV 有条件给 where 和 unit_column。Decimal 有限值，数学负号转连字符。difference 为目标减参照，拒 %，percentage_points 仅收 %，结果 pp。ratio 为目标除参照，relative_percent 为差除参照乘百，relative_decrease_percent 取其相反数，除法拒零分母。places 整数 0–12，半值远离零，消除负零保留尾零。模板恰一处 {value} 且有上下文，百分数带 %，百分点带 pp、百分点或 percentage point。

空表、主张或 SVG 重号、主源越根、目标打不开可直接中断。PDF 子进程失败也可能无表。普通问题和计算越根进入 issues，报告含 artifact、artifact_sha256、claims、review_ids，逐项看 locator_check 和 recomputed 的 operation、value、reference、unit、unrounded、display、display_found。待核时写后非零。

## proof

~~~sh
python "$D" proof revision.svg final --before original.svg --protect scale --dpi 300
~~~

独立默认 200，dpi 正整数。先 Inkscape，缺失且含 marker、pattern、mask、filter 任一元素则 Chromium，否则 CairoSVG，仅导入缺失用 MuPDF。执行失败停止。浏览器要求合法裸数、px、pt、pc、mm、cm、in，缺失或百分比从 viewBox 取，按 96 CSS px/in 打印，image 限 data: 或片段，禁脚本和网络。先同名 PDF 再 pdftoppm 第一页 PNG，纯白拒。export-check.json 记录 source、sha256、dpi、editable_ids、renderer、pixels、ink_bounds。仅有 --before 时比较 added、removed、modified、protected_changes。可重复 --protect，原缺、消失或变更均写后非零。摘要按 ElementTree 规范化。reference-render/before.pdf 和 before.png 来自重渲。相同尺寸看 difference.png 和 changed_pixel_bounds，尺寸不同看 original_pixels。祖先和共享样式可能影响未变子树。

## verify

~~~sh
python "$D" verify /input/case.json /app/output notes.md --draft result-draft.json
python "$D" verify /input/case.json /app/output notes.md
~~~

示意草稿，仅在合同一致时适用。

~~~json
{"case_id":"sample","status":"complete","editable_source":"scene.svg","export_artifact":{"files":["scene.pdf","scene.png"]}}
~~~

合同列表取全部键，字典先 required，再有 properties 时无额外必需键，否则取全键。properties.type 可并集，布尔不作数字。仅顶层。两个实物字段递归读字符串、数组及 path/file/filename/files/artifacts/pdf/png/pptx/svg/preview，自动后缀 pptx svg pdf png eps jpg jpeg tif tiff。必需实物字段在 success、completed、complete、ok、成功或完成时各自须有文件。其他状态也检查已列实物。额外件显式给出。真实路径须在输出根，非空去重。SVG 须含图元，PPTX 读包和页，PDF 逐页读显示列表或缺库用 pdfinfo，位图验格式及解码，EPS 和未知扩展只查文件。字段中恰单对 PPTX 与 PDF 比页数。自行核对角色和内容。通过显示文件数，有草稿才原子安装 result.json，失败保留旧版。

## demo

仅安装检查执行 python /skills/weekly-skill/diagram.py demo。合成示例用相机分流测亮度及色调，联合判定失败返回。临时目录内断言布局、证据、标签、无标志循环被拒，以及带变换曲线在 CSS 反接前后距离由 0 变 132。成功打印 demo OK 并清理，失败看打印的目录和各段退出。
