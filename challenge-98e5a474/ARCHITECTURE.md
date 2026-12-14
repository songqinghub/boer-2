# Source-Bound Scientific Diagram Engine

1. case_brief 定位材料。执行者先独立列出事实和禁止项，再编写图形规格。_spec 读取 facts，ledger.prepare 固定原文摘要，evidence 按页、字段或单元格读取。引用和抽取的语义分别审查。
2. run 选择图、表、返修。layers 对非反馈有向边排序，必要时用 Tarjan 分量缩点。_svgdraw 测量文字、给端口分配位置、选避障路径。relations.RULES 共用线型、端头、颜色、图例和语义约束。
3. 编辑在副本上执行。source_edit 保存授权、元素级结构和继承引用图，追踪父组、后代和共享定义。svg_proof 通过原稿与去除保护对象的临时渲染取得保护区掩膜。只在工作区保存完整前态。
4. ledger.audit 从成图读取元素与路径，结合独立事实检查覆盖和语义。final_verify 复用同一 SVG 散列对应的结果，再核对 PDF 预览箭头、数据、版本与保护区。_deliver 调用 verify.validate 验证暂存合同和实物，备份后更新，失败回退。失败目录可检查，不应把旧交付当次新成果。
5. 原子性以单次运行和独占输出目录为前提。保留兼容命令，独立事实审查依赖新版入口和独立材料清单。