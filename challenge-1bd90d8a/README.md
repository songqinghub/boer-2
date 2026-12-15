# Traceable Science Charts 1.1.0
challenge-1bd90d8a · source_value_chart

将本目录内容安装在 /skills/weekly-skill，直接从 SKILL.md 开始。用户最少提供任务与可定位原件，按实际运行合同提供 case.json。常规产物是可编辑 SVG 和独立 Python 重画脚本，保留冻结输入与证据；额外格式按请求及环境决定。命令与演示见入口，逐项参数见 scripts 下各命令的 --help，详细数据、表达和预设见 references。教学例为虚构的 A、B 长度 1.20、3.50 mm，SEM 0.00、0.40 mm，n=3，预期两个柱组、六条映射、四条数值链接。禁止当实验记录。

运行核心、XML/ZIP 表格读取和校验只依赖 Python 3.10+ 标准库。离线运行。真实预览另需许可的 CairoSVG 或 vl-convert、rsvg-convert、Inkscape 命令之一。页面查看、PDF 渲染及字体确认需要环境提供相应资源。第三方软件、字体与原件未随包分发，各守其许可。不宣称特定平台资源或得分。只处理受信任的本地文件，执行已有脚本、渲染 SVG 之前检查来源及外链，不执行公式。

以委托方生产正文和本项目 1.0.1 为基础，增加按需能力与说明。算法按所给技术规格独立实现，配套文字、教学数据及测试为本项目编写。未引入其他作品代码。参考方向与版本见下文。对本项目新编程序、配套资料及合成例，在权利人有权授权的范围内，允许使用、复制、修改和分发，请保留此来源和许可说明。按现状提供，无担保。受托正文及用户材料的权利归原权利人，公开分发前另核授权。

常规新图可用 build --checked-row 在一次本地命令内完成既有机械核验，详见 SKILL.md。无需同时运行分步流程，用户原稿和特殊格式要求走对应专用路径。程序不调用外部模型。测试和练习不属于正常运行步骤。

## 扩展示例与来源
完整操作见 references/extensions.md。示例为虚构的两通道采样，见 examples/notes.txt。沿用 Python 标准库，不增加强制依赖。以下公开实现仅用于设计对照，不是运行时资源，不需要联网。未复制外部代码、说明、测试数据或正式案例。
- [jiang 的逐格回读与修订检查](https://github.com/jiang123asad/cugb-p2-scientific-skills/tree/13387c8935808fd1b3fd8b7687d4b34ff1d78070/02-source-value-charts)
- [EXIST-D 的类别文字布局](https://github.com/EXIST-D/SH-bohrium-cugb-skills/tree/7ec81332ead87a50edc8036405dcdcc94c303f0d) 与[计划缺口和图例排版](https://github.com/EXIST-D/SH-bohrium-cugb-skills/tree/9aa5602ad076eccdf31247643cf601f8cf181ec9)
- [多面板配置思路](https://github.com/small-mouse-zjc/cugb-p2-scientific-skills-20261206-rebuild/tree/3732801276e0e410b105b014e04eac114784fe6f/v2/q02)

