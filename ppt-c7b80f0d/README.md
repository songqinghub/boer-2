# paper-to-academic-ppt

从 [SKILL.md](SKILL.md) 开始。适用于科研报告的新建和起始稿局部改编。执行者负责理解真实论文、制作页面计划、核对证据与确认视觉质量。程序按计划生成可编辑 PPTX、逐页讲稿、真实 PDF 和结构化记录。

## 调用

推荐 Python 3.11、python-pptx 1.0.2、PyMuPDF 1.27.1、Pillow、LibreOffice 26.2 或兼容版本，可用 pip install python-pptx PyMuPDF Pillow 安装 Python 依赖。LibreOffice 须提供 soffice 或 libreoffice 命令，中文字体须在制稿和导出环境中均可用。评测环境先检查已有依赖，不依赖联网。原生 Office、字体和论文的使用条件遵循各自来源。

```bash
python scripts/inspect_env.py -o work/env.json
python scripts/inspect_template.py input/template.pptx -o work/map.json
python scripts/pipeline.py work/plan.json --input input --work work --out output
```

[最小计划和字段说明](assets/example/plan.md)含输入、示意输出和编辑示例。参考 [默认结果字段](references/output-schema.md)、[逐页大纲](templates/slide-outline.md)、[版式建议](references/pptx-layout-rules.md) 和 [自评参考](references/scoring-rubric.md)。题目实际工单优先。入口给出复核及终检命令。程序会建立独立工作缓存，输入、工作、输出目录分离。审核后把 --approval work/approval.json 加到最后一条命令。不要在旧案例输出目录运行新案例。

## 组件与限制

deck_ir.py 约束页序、标识、引用、字段及摘要，evidence_engine.py 核对来源、定量对比及分面。template_geometry.py 提取独立版式保护区域，build_deck.py 写真实形状与修改清单，pdf_inspector.py 导出并检查文字行和图片，pipeline.py 管检查点和交付。三个 validate 脚本保留独立命令。仅有标准库时仍可做 JSON、Markdown 与 Office XML 基础检查。命令行检查不会自动证明因果关系或模板符合度。复杂公式、图像标签、内嵌动画、混排字体、非标准合同和要求增删原页的任务需要执行者介入。PDF 检查基于可提取的文字行，须对照 PNG。缺少条件时如实保留部分成果。

## 维护与来源

延续原版本公开的开发参考 [bor 固定快照](https://github.com/2652529562-bot/bor/tree/c7c843254867ccb513f24e2f3446d85f9810db4a)。本次独立实现参考了 [Xiasts 的渲染检查](https://github.com/Xiasts/zzu-p2-06-paper-to-academic-ppt-skill/tree/bcf2c214f754a044312c7d0d2e3a78db21636a07)、[grok 的计划组装](https://github.com/hehekevin/boerproduct/tree/43d48227cba823a13b0be98f8a40feb11298ef9b/week4/grok/slides-学术幻灯片/ppt-c7b80f0d_论文转学术PPT)和 [q06 的定量核对与编辑保护](https://github.com/shaxiaoguang123/bohrium-cugb-round2-skills/tree/623b459b6576f6b1645fc5927113f67050a16984/q06)思路。更新检查器后应重复模板新建、局部编辑、分面定位和中断恢复测试。
