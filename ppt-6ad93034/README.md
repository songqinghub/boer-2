# 研究演示编辑器 1.1

以 SKILL.md 为运行顺序。按当前操作查阅下列接口。下文命令在 /skills/weekly-skill 下执行，参数均换成实际路径。本地可将 input、work、output、安装目录分别映射到独立可写项目下的相应路径，原料只读。先查环境及工单许可。Python ≥3.10，缺包且允许安装时运行 python -m pip install "python-pptx>=1.0" Pillow，建议锁定 python-pptx 1.0.2。可选 python -m pip install PyMuPDF。无联网许可仅用已有环境或获准的离线轮子。python-pptx 和传递依赖 XlsxWriter、lxml 分别为 MIT、BSD-2、BSD 系列，Pillow 为 HPND 风格，PyMuPDF 适用 AGPL 或商业授权。依赖取自相应上游发行包，不在此分发。LibreOffice 属 MPL 2.0 等，PowerPoint 需本机有效许可。

## 检查
python slides.py inspect INPUT_PPTX REPORT_JSON

先建报告父目录。按 source_sha256 绑定输入，slide_size_inches 为宽高。masters 计全部，layouts 仅首母版，版式 index、每层形状 index 从零起，placeholder idx 另算。box 为英寸左上宽高，占位两位、页面三位，组内按对象坐标。slides 的 page 从 1 起，查 layout、notes、shapes。runs 铺平列文字、字体、pt、粗体，null 可能是继承。表看 rows，图看 chart_type、首绘图区 categories 及 series，chart_data 不可读须另核。children 仅供定位。不会保存原稿。

## 计划与建稿
python slides.py build PLAN_JSON NEW_PPTX [--template PPTX]

UTF-8 对象。slides 非空，required_slides 取真才比原值，勿传字符串。每页必有 title。body 用字符串或列表，notes 是讲稿，evidence 为字符串数组，二者之一非空才写备注，顺序为讲稿、Sources、Transition（transition）。seconds、顶层 audience、duration_seconds、evidence_map、qa（question、answer、pages）不自动写页。无模板 13.333 × 7.5 英寸。传模板清样页，保留母版与尺寸。layout_index 转整数直接取首母版布局，越界失败，使用非负值。缺省按 role 小写 cover/title 先查 title 再 cover，否则有 visual 查 two content 再 picture，无则 title and content 再 content，最后 blank 或末布局。关键词优先，无翻译。

占位按类型子串取最大面积，标题可能占到 SUBTITLE，只有原样小写 cover/title 正文才找副标题，其他找 BODY/OBJECT/CONTENT/TEXT。冲突或缺槽加框。模板命中保留继承。其他标题 48 字起 22 pt，较短 26 pt，正文按面积与长度取 15–22 pt。有视觉且独立正文槽宽超过画布 58% 时只设宽 42%，继承高度可能变零。始终查看渲染。

visual 选一个。image 的 path 相对计划文件，原比例居中。table 的 rows 为二维数组，短行留空。bar 为簇状竖柱，line 为带点折线，都用有序 categories 与 series（name、values），多系列有图例。box 为英寸 [左,上,宽,高]，起点非负、宽高正，建稿省略或空框按有正文靠右、无正文居中铺放，不防右下越界。caption 在原框底下 0.04 英寸另占 0.35 英寸，给出处留空间。

### 原始 CSV 核对，可选
仅针对工单原始的 UTF-8 逗号分隔表（接受 BOM）。见 example.json 与 measurements.csv。把 csv_check 对象放在 visual 或 chart_data、add_bar、add_table 动作内，path 相对于计划或动作文件。至少两行两列，首行表头、首列类别，可用 transpose 布尔值整体转置。图表按顺序核系列名、类别、数据长度和十进制数值，名称非空且唯一，左上角不参与图表比较。图表 3.10 与 3.1 数值相同，原始精度另在标注中保留。表格连左上角逐格按字符串比较，尾零有区别。首处值冲突报源 CSV 一基记录行列，失败不保存该批。成功的 .report.json 中 csv_checks 记文件摘要、范围和方向，编辑另含动作序号。它只核当步输入，后续动作可能再改，仍需回读最终成品。文本、备注、非 CSV、只改一格、缺值、百分号、换单位、子集、勘误未同步等由运行者对原件核验。
建稿 layout_review 的 index 是顶层索引。显式字号估算按东亚宽字符 1 em、其余 0.5 em，估高超过框高 110% 提醒，未显式字号跳过估算。后加视觉与估计文字区交叠至少 8% 提醒。缩放、继承、旋转和透明度都可能影响判断，程序不会自行重排。

## 修改
python slides.py revise START_PPTX EDITS_JSON NEW_PPTX

另存到新路径。UTF-8 数组按序基于前一步执行，全部成功才保存，失败不会清旧目标。每项 page 为一基整数，type 见下，evidence 给出处。可选 shape_index 是所有顶层形状中的零基索引，要求唯一命中。
- replace_text 用 before、after，先匹配形状，再检查单段唯一非重叠命中，区分大小写，不跨段，跨 run 用首个相交样式。
- table_cell 先定唯一表，row、column 从零起，before 须等于整格，再按上项替换为 after。空原串不可改。
- notes 的 before 非空则须存在且全部换为 after，空或缺省会覆盖整页备注，富文本可能丢失。
- chart_data 给 before_categories、before_series 的有序完整精确快照和新 categories、series。系列数不变，可改类别。核缓存和工作簿。不会联动正文等。
- add_table 用 rows，add_bar 用 categories、series。追加到末尾，box 缺省 [7,1.6,5,4.5]，不腾空间，不加图注。
不支持直接编辑组内对象、重排、换图或增删系列等，按入口处理。建稿和修改会建输出父目录并另写 NEW_PPTX.report.json，含摘要及页面或变更简表，另核实际差异。不要复用旧输出名。

## 渲染
python slides.py render INPUT_PPTX DEST_DIR

每版独立空目录。PATH 依次找 soffice、libreoffice，均无且 Windows 才用 PowerShell + PowerPoint COM，关闭其他 PowerPoint 工作后使用。转换超时 180 秒，失败不切换。检查本次同名 PDF。有 fitz 时比页数并以 1.4 倍输出 slide-01.png 等。无此模块手核 PDF。留意隐藏页和字体；工具不清旧预览，旧 PDF 可能造成假成功。

render-review.json 记录成稿、PDF 和实出的逐页 PNG 摘要。输入在导出中变化，或已有 PDF 的修改时间、字节数和文件标识均不变时退出失败。该保护不能代替分版空目录。page_count_checked 为 false 时人工核页。文字层检查按 NFC 归一并忽略空白，比较顶层文本段落和表格格值，最多列六处，重复文本或字体编码会误判。同页 PDF 词框中心落入后加图片且对应文稿文本时提示 possible_cover。不涵盖组内、图表标签、所有遮盖与裁切，透明图也可能触发。不要把辅助记录直接替代工单结果。

## 审计
python deckcheck.py INPUT_PPTX REPORT_DIR

看 deck-audit.json。无页、超出 9525 EMU、非空顶层文本显式字号 <8 pt、普通图片相对变形 >5% 为硬错，退出 1。无真正标题槽及至少三页时不足 N−1 页出现短数字仅告警。未覆盖组内、表格字号、图标签、裁切、遮挡或科学内容。成功返回 0，制作用法错误 2，其他错误看 stderr。各命令独立，不会生成案例结果。

## 独立示意，勿用于正式选材
虚构输入为教学演示。示意记录 §1 规定相同位置单点测厚，§2 记录甲 10、乙 12 微米。给材料课同学讲 40 秒。example.json 是已填好的两页示意计划。在包目录执行以下命令，demo 使用未占用的可写路径。示例只演示接口，不规定正式文件名。

```sh
python slides.py build example.json demo/demo.pptx
python slides.py inspect demo/demo.pptx demo/read.json
python slides.py render demo/demo.pptx demo/v1
python deckcheck.py demo/demo.pptx demo
```

示意输出为 built、2 页，第一页面向测点，第二页为可编辑竖柱，类别甲乙、系列厚度（微米）值 10、12。检查 demo/demo.pptx.report.json、read.json、v1/demo.pdf 和条件生成的两张 PNG。默认空白布局有两条标题槽告警，硬错应为零。轴范围由 Office 决定，留意截断轴造成的视觉放大。若用于正式任务先回源核数和检查图表显示范围。
