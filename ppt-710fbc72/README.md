# 科研演示模板适配

先读根目录 SKILL.md。按其中的顺序操作，所有脚本从技能根目录调用，工作区与输出区均用本次任务的绝对路径。工具不替运行者判断主张、证据或可改范围。

## 环境与来源

建议 Python 3.11，制作和审计使用 python-pptx 1.0.2（MIT）和 Pillow 11.3（HPND）。PDF 可用 PyMuPDF 1.27（AGPL 或商业授权），或已安装的 Poppler 命令（GPL）。导出使用 LibreOffice（MPL 2.0 等）或 Windows PowerPoint（商业授权，需 pywin32），栅格化可用 Poppler、MuPDF、Ghostscript 或 PyMuPDF。字体查询使用 Fontconfig。仅调用本机已获授权的软件和字体，按相应发行版条款使用。包内没有这些依赖、模板、字体或论文。工具按委托方提供的操作与接口规范独立实现，入口正文由委托方提供。使用者须核实输入和再发布许可。无主库时独立稿不继承指定模板，不能执行主库审计。命令帮助用 python tools/compose.py -h 等查看。

模板建议准备空的宽屏 PPTX，保留标题、正文和空白版式及主题。先检查页面、母版和字体。实际槽位可能沿用旧画幅。原有项目符号可能与文本符号重复，必要时在授权副本修正并复查。构建会追加页面。图片路径使用绝对路径，表格单元写字符串，避免向主库传 JSON 颜色。预览必须用新空目录。工具报告不能证明事实正确、放映效果或授权范围。

## 最小输入示意

/input/case.json 可为
```json
{"case_id":"demo","output_contract":["case_id","status","template","deck","verification","format_fit_table","inheritance_chain","slide_diff","checks","gain","font_color_layout_mapping","evidence_map","render","degrade_chain","uncertainty","changelog","rationale"],"template":"theme.pptx","source":"record.txt"}
```
另备 theme.pptx、task.md（“用所附模板为组会做一页中文观察摘要，讲一分钟，保留限制”）、record.txt（“室温下样条可弯曲。未进行耐久试验。”）。正常执行由 Agent 读原文后写计划与证据。结构片段例如
```json
{"slides":[{"no":1,"role":"观察","layout":"bullets","title":"室温观察","bullets":["样条可弯曲","未进行耐久试验"],"notes":"从试验条件讲起，请听众区分一次弯曲和反复使用。若被问到寿命，指出尚无耐久试验，不能据此给出使用期限。"}]}
```
对应证据行示意
```json
{"slide_no":1,"claim":"室温观察不能说明耐久性","type":"text","locator":"record.txt 第一句至第二句","quote":"室温下样条可弯曲。未进行耐久试验。","figure_mode":null}
```
输出示意为 output/deck.pptx、deck.v1.json、evidence_map.jsonl、template_report.json、layout_log.json、fit_audit.json、verify_report.json、deck.pdf、previews/、result.json。状态、页数与路径以本轮实件回读为准。换案例另建目录并按新合同重做，禁止沿用示意数据。
