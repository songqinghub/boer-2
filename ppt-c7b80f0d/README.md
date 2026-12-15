# 论文演讲助手

调用示例：“请按我给的论文、听众、时长和模板做一套可编辑的组会演示，附逐页出处、讲稿和真实预览，修改后再核对。”

将目录解包后让执行者读取 [SKILL.md](SKILL.md)，提供原始论文、案例要求以及可用的模板或起始稿。执行者负责理解、取舍、编程制作和查看图像。kit.py 只测量和检查，不会生成报告内容。普通使用从入口开始，数据与异常示范按需见 [guide/examples.md](guide/examples.md)。

Python 3.9+。基础检查仅用标准库。推荐在具备安装权限的环境准备 python-pptx、PyMuPDF、Pillow，另可用 pdfplumber、pypdf、Poppler，导出用 LibreOffice 与实际字体。在 Windows 优先让 soffice.com 位于可搜索目录。无第三方包时只读 OOXML 可得属性。缺少制稿或渲染能力时见 [降级处理](guide/recovery.md)。不附带字体、原始论文或第三方软件。

下列示例假设在安装根下运行，输入和成稿均已存在。替换为当次真实路径。假设主文为 input/paper.pdf。非 PDF 改用 --by-page 取代 --source 及其两个参数。无新预览时省略 --preview 及路径。无模板跳过布局命令，有独立起始稿另测，无案例文件省去 --case 及其值。

```bash
python kit.py env -o work/env.json
python kit.py layout input/template.pptx --output work/layout.json
python kit.py result output/result.json --case input/case.json
python kit.py notes --notes output/slides.md --result output/result.json --source P1 input/paper.pdf
python kit.py deck output/deck.pptx --result output/result.json --case input/case.json --preview output/deck.pdf
```

探测结果可省略输出选项直接读标准输出。检查返回 0 表示无结构错误，仍需查看警告，1 为文件实质问题或内容错误，2 为调用、路径或 JSON 语法错误。基础校验不核实论文事实、分面指向、版面和实际可讲性。按 [复核表](guide/review.md) 逐项回看原始材料与真实渲染。维护时保持命令与入口一致。

review.py 随 kit.py 一起安装。notes 的 --source 可重复传入已核实的来源 ID 与 PDF 路径。deck 的 --preview 读取本轮导出的 PDF。它们在原命令里产生独立复核提示，无需额外模型或新服务。仅查基础结构时可省略扩展选项。把已有原稿作为输入时，先确认哪些页和备注受保护，复核提示不会扩大编辑授权。
