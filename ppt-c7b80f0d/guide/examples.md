# 按需查阅的两个示范

## 语音分段（合成）
输入及输出仅示意字段，文件名、布局、success 均为假设，本示例不附真实成品。单页短文 Timing 原文为 “Both methods used the same 50 clips. Table 1. Median delay: fixed 80 ms, adaptive 60 ms.” 结果页图注可写“表1｜同批片段，延迟中位数（ms），两列原值见 [E002]，差值见 [E003]”。标题、讲稿追问和数据定义如下。

```json
{
  "case_id": "demo-speech",
  "audience": "语音组",
  "duration_minutes": 2,
  "max_slides": 2,
  "language": "中文",
  "output_contract": {
    "slides": "array",
    "task_type": "paper_to_ppt"
  }
}
```

```json
{
  "case_id": "demo-speech",
  "status": "success",
  "status_reason": "",
  "result": {
    "task_type": "paper_to_ppt",
    "audience": "语音组",
    "duration_minutes": 2,
    "max_slides": 2,
    "narrative_outline": {
      "research_question": "能否缩短等待？",
      "background_gap": "比较需统一录音",
      "methods": "同批比较",
      "key_evidence": [
        {
          "ref": "Table 1",
          "claim": "自适应方案的中位延迟低20毫秒",
          "evidence_refs": [
            "E002",
            "E003"
          ]
        }
      ],
      "conclusions": "本批中位数相差20毫秒",
      "limitations": "不评准确率"
    },
    "slides": [
      {
        "slide_id": "S01",
        "role": "title",
        "title": "语音分段的等待时间",
        "claim": "在同一批录音上比较两种分段方式",
        "key_points": [
          "两种方法处理相同的五十段语音",
          "以等待时间中位数衡量延迟"
        ],
        "figures_tables_refs": [],
        "evidence_refs": [
          "E001"
        ],
        "speaker_notes": "【衔接与开场】一句话结束后需要等待多久？【深度解读】先固定片段，避免内容差异影响判断。【Q&A 预判】样本相同吗？两组共用素材。[E001]",
        "layout_ref": "Title Slide"
      },
      {
        "slide_id": "S02",
        "role": "result",
        "title": "自适应方案的中位延迟低20毫秒",
        "claim": "仅针对本批录音的延迟中位数",
        "key_points": [
          "固定方案的中位延迟为80毫秒",
          "自适应方案的中位延迟为60毫秒"
        ],
        "figures_tables_refs": [
          "Table 1"
        ],
        "evidence_refs": [
          "E002",
          "E003"
        ],
        "speaker_notes": "【衔接与开场】现在对照同一项指标。【深度解读】表1中用固定列减去自适应列，差20毫秒。[E003]【Q&A 预判】能证明识别更准吗？表中只测了等待时间。[E002]",
        "layout_ref": "Two Content"
      }
    ],
    "deck_file": "deck.pptx",
    "render_file": "deck.pdf"
  },
  "evidence": [
    {
      "evidence_id": "E001",
      "source_id": "P1",
      "claim": "同一批50段录音",
      "kind": "reported",
      "depends_on": null,
      "reasoning": null,
      "anchor": {
        "page": 1,
        "printed_page": "1",
        "section": "Timing",
        "figure": null,
        "table": null,
        "equation": null,
        "quote": "Both methods used the same 50 clips."
      },
      "interpretation": "只比较该批片段，不评价准确率"
    },
    {
      "evidence_id": "E002",
      "source_id": "P1",
      "claim": "两种延迟中位数分别为80、60 ms",
      "kind": "reported",
      "depends_on": null,
      "reasoning": null,
      "anchor": {
        "page": 1,
        "printed_page": "1",
        "section": "Timing",
        "figure": null,
        "table": "Table 1",
        "equation": null,
        "quote": "Median delay: fixed 80 ms, adaptive 60 ms."
      },
      "interpretation": "只比较该批片段，不评价准确率"
    },
    {
      "evidence_id": "E003",
      "source_id": "P1",
      "claim": "中位数相差20 ms",
      "kind": "inferred",
      "depends_on": [
        "E001",
        "E002"
      ],
      "reasoning": "80−60=20 ms",
      "anchor": {
        "page": 1,
        "printed_page": "1",
        "section": "Timing",
        "figure": null,
        "table": "Table 1",
        "equation": null,
        "quote": "fixed 80 ms, adaptive 60 ms"
      },
      "interpretation": "只比较该批片段，不评价准确率"
    }
  ],
  "uncertainty": {
    "not_reported": [
      "准确率"
    ],
    "uncertain": [],
    "inferred": [
      "[E003] 差20 ms"
    ],
    "conflicts": []
  },
  "sources": [
    {
      "source_id": "P1",
      "type": "paper",
      "path": "demo.pdf",
      "readable": true,
      "notes": "合成单页"
    }
  ],
  "change_record": [
    {
      "step": "selection",
      "reason": "只比较延迟"
    }
  ]
}
```

## 真实论文的读法

Vaswani 等，Attention Is All You Need，[arXiv:1706.03762v7](https://arxiv.org/abs/1706.03762v7)，2023-08-02 版本。按 PDF 物理页核查。问题是如何减少序列模型中的顺序操作，再问译文质量能否保持。

- “自注意力减少了必须串行的步骤”对应物理页 6 表 1 和紧接的说明。比较的是层内顺序操作数，不能直接解释为所有长度下的实际耗时。
- “英德测试集上大模型得到 28.4 BLEU”对应物理页 8 表 2，newstest2014 的 EN-DE 列，base 为 27.3，big 为 28.4。可以推算差 1.1 BLEU，不能称为准确率提升 1.1 个百分点。
- “增加头数并非总能改善翻译”对应物理页 9 表 3 的 A 组，英德开发集 newstest2013，4 头 25.5、16 头 25.8 BLEU。不能把开发集 25.8 当成表 2 的测试结果；表 3 的困惑度按词片计算。

假设冲突练习（非论文发现）：若同模型、同测试集、同评测方法的正文改写为 28.1，而表仍为 28.4，先查勘误。未解决时屏幕标明表值及分歧，备注列两处位置，conflicts 与 change_record 说明暂采表值的依据并保留争议，不取平均。若其实是不同数据集，分别标注条件即可。
