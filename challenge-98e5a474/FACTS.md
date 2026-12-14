# 事实清单与成品核对

## 最小试用

从 Skill 目录执行 `python ledger_example.py demo`，再执行 `python run.py demo/spec.json`。demo 必须是新目录。合成示例将传感器、控制器和驱动器写入五条事实，按采样条件画输入，按明确证据画抑制。demo/output 中应看到可编辑 SVG、PDF、PNG、合同结果及核验报告。删掉规格中的 block 边、保留独立清单再运行，预期报 REQUIRED_MISSING，并保留上一版交付。

## 先读材料

`ledger` 是相对 spec 的 JSON 数组文件路径。也可把数组放在 spec 的 facts 键。两者只选一个。原有低层命令及无清单的旧规格继续可用，DECLARED_ONLY 代表只核实已声明内容，无法证明事实齐全。

```json
{
  "fact_id":"limit", "fact_type":"relation",
  "subject":"c", "predicate":"inhibition", "object":"d",
  "direction":"forward", "polarity":"negative", "conditions":[],
  "certainty":"explicit", "requirement":"required",
  "source_refs":[{"file":"source.txt","quote":"The controller inhibits the drive"}],
  "basis":"The statement attributes inhibition of the drive to the controller."
}
```

- 每条事实用稳定且唯一的 fact_id。绘图对象以 fact_id 连接，省略时按 id 匹配。来源按 inputs 目录定位，首条引用可自动带入绘图对象。原文位置应精确到能判断限定关系的语句。只找到引文不能证明释义正确。
- 每个引用均需 file 和 quote。PDF 加物理页 page，CSV 加 record、column、unit，存在单位列时填 unit_column。页码和表头后的记录号从 1 起。JSON 用具体 pointer，SVG 引用用 element_id。可选 sha256 锁定原材料。数值列须核对行选择、单位、误差定义和有效位数。
- certainty 取 explicit、contextual、inferred、unresolved。requirement 取 required、optional、prohibited、unresolved。禁止项与未决项不画。没有方向证据时不要强行赋方向。仅允许绘制推测时用 inferred 并说明。正负作用必须填 basis，解释为何该引文支持作用和方向，先排除纯共现、逆因果和条件差异。
- conditions 是字符串数组。条件受限的关系在绘图项中写相同数组，并将条件原样放进 label。通用工单限定也可放在图注中，不应伪造每条边的实验条件。

| fact_type | subject、predicate、object 如何填 | 其他约定 |
|---|---|---|
| entity | 实体 ID、entity、可见标签 | 默认方向 none，极性 neutral，两项显式填写 |
| relation | 源 ID、规则名、目标 ID | 方向及极性见下文，绘图项填 from、type、to |
| group | 组 ID、containment、直接成员 ID 数组 | 方向 nested，极性 neutral，使用 groups 表达 |
| attribute | 对象 ID、属性名、显示值 | 文字用绘图实体的 subject、attribute 和 label，编辑用 subject、field 和 new |
| edit | 原图元 ID、edit、新值 | 另写 field、old，柱高编辑以 bar 为 field、object 为 null，复制标定 bar；同一对象修改两项请设不同 fact_id。spec.revision 为原始整数版本 |
| series | 系列 ID、series、图例标签 | 加 file、x、y、records、where、unit。records 是所选原始行号数组，纵轴标题含单位 |
| attribute（表联动） | 行键、数值列名、原始数值字符串 | fact_id 为 table:行键，引用包含原表单元格及单位；映射中声明分界和图例依据 |

关系表见 [relations.py](relations.py)。binding、association、contrast、inferred 无向，direction 填 none。其他连线填 forward。activation 是 positive，inhibition 是 negative，其余是 neutral。sequence 表达先后，dependency 表达依赖，input、output 区分进出，conversion、transport、flow、indirect 依材料使用。feedback 类型表示明确回路，也可保留原作用类型并加 feedback 布尔标志。出现无标记环时保留边并提示复核，不能仅凭环路判定反馈。

## 验收

fact-audit.json 记录事实、双向索引、来源哈希、导出哈希和问题。fail 阻止替换成品，unresolved 保留 partial，warning 提请复查。工作区保留授权、差分和失败证据。只有经材料复核允许的改动才可进入计划。检查共享定义、保护区、编辑前后版本和实际成图。外部样式、遮挡、复杂路径及任意 marker 的尖端仍需结合原图和最终预览人工判断。必要时使用 ports_audit.py 核实外部 SVG 端点。