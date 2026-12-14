# 统一页面计划示例

以下是合成的接口样例。准备一个真实 template.pptx，source.txt 中有一行 “A reference channel measures drift.”，case.json 中 case_id 为 demo，页数上限为 1。输入文件放在 --input 目录。先核实内容，再执行 README 的命令。此例演示一页方法说明，不是正式案例答案。

```json
{
  "case_id": "demo", "template": "template.pptx",
  "sources": [{"source_id":"P1","path":"source.txt","type":"paper","readable":true}],
  "result": {
    "task_type":"paper_to_ppt",
    "narrative_outline":{"research_question":"How can we track drift?","background_gap":"Signal levels vary","methods":"Reference channel","key_evidence":[{"claim":"A reference channel measures drift","evidence_refs":["E001"]}],"conclusions":"The reference tracks drift","limitations":"No magnitude reported"},
    "slides":[{"slide_id":"S01","sequence":1,"role":"method","master_id":0,
      "claim":"A reference channel measures drift","claim_type":"reported",
      "key_points":["Measure the reference","Track signal drift"],"assets":[],
      "evidence_refs":["E001"],"speaker_notes":"Why record a reference? It identifies drift. How large is it? This excerpt gives no size. [E001]"}]
  },
  "evidence":[{"evidence_id":"E001","kind":"reported","source_id":"P1","claim":"A reference channel measures drift","anchor":{"section":"Methods","quote":"A reference channel measures drift."}}]
}
```

初次输出包括可编辑标题、要点、来源和备注，slides.md 的 S01 引用 E001，result.json 的状态为 partial，核对通过后见入口的批准步骤。工作目录保留模板地图、页摘要、原页差异、证据清单、PNG 和几何诊断。可运行更完整的[原有合成格式参考](example.md)所描述的人工制稿流程；它是结果格式展示，不能原样当成新计划。真实论文示例见 [Transformer](real-paper-demo.md)。

## 字段约定

- 文件名相对输入根。PDF 证据的 anchor.page 从 1 开始，quote 填可逐字回查的短片段，section、figure、table、panel 和 caption 按适用情况填写。图像 PDF 不可搜索时先做可靠的文本提取或走人工回查路径。reported、inferred、illustrative、pending、unsupported 区分直接、推断、示意、待定和无支持。后两者不能支撑已完成页面。扩展字段仅用于内部计划，正式合同若只接受两种，应将示意与未确认项目移至素材来源和不确定性。
- 每个定量来源各有一个 measurement，例如 `{"dataset":"Set A","metric":"conversion","unit":"%","group":"baseline","setup":"12 mW","statistic":"mean","value":"18"}`。原文引句必须同时出现所有条件和唯一带单位读数，另一组 corrected 同条件为 26。推断项设 kind 为 inferred、depends_on 为 ["E003","E002"]、reasoning 写计算依据，comparison 为 `{"test":"E003","control":"E002","mode":"absolute","delta":"8","unit":"pp"}`。标题和备注保留组名、指标和 “8 pp”，标题实验组在前。中文百分点设置 points 和 unit 同为“个百分点”。relative 使用相对百分比，分母必须正，不能精确表达时保留算式和原值走人工复核。不要给原文没有的条件补默认值。
- 页面用 S01 等稳定编号，顺序重排只改 sequence 和数组次序。备注引用集合须等于该页 evidence_refs。推断页 claim_type 填 inferred。assets 内每次放置有唯一 asset_id 和 evidence_id。原生表格用 kind=table，rows 包含表头；chart 是首列类别、其余列数字的原生柱图。图表数值必须匹配来源，列明单位。核对后才填 source_checked。裁图用 `{"kind":"crop","asset_id":"fig1b","evidence_id":"E003","figure_id":"Fig. 1","panel":"(b)","bbox":[100,120,390,430]}`，对应 anchor 需有相同 figure 和 panel、唯一 caption。仅支持未旋转页的可识别标签。静态图片用 kind=image 和 file，相应 figure_id 一致。位置用点数 [左,上,右,下]。style 可指定 font、ink、body、accent，颜色用六位 RGB。master_id/layout_id 从 0 开始。
- 编辑时顶层 starter 填真实文件，每页 original_id 取测绘值。固定页 locked=true，保留原有标题、要点和备注。允许修改正文形状 5 和备注的页填 `"allow":[5,"notes"],"edits":{"5":"key_points"}`，图像替换可用 "asset:fig1b"。不允许编辑的形状保持原状。未列入 allow 的内容不会主动修改。若锁定页没有标题、不能加入证据标记或无法满足内置格式，应维持原稿，用独立映射和外部讲稿说明，走手动编辑路径。
- 为避免内容变化后沿用批准结果，使用原始计划作为输入。不要把缓存的 verified_digest 或 object_map 当作新计划填写。
