#import "@preview/fletcher:0.5.8" as fletcher: diagram, edge, node
#import "@preview/tablex:0.0.9": tablex

#set page(margin: 1.6cm)
#set text(size: 11pt, font: ("Latin Modern Roman", "Noto Serif CJK SC"))
#set heading(numbering: "1.")

#let title(body) = [
  #align(center)[
    #text(size: 20pt, weight: "bold")[#body]
  ]
]

#let subtitle(body) = [
  #align(center)[
    #text(size: 10pt, fill: rgb("666666"))[#body]
  ]
]

#let boxstyle = (
  node-fill: rgb("F6F7FB"),
  node-stroke: rgb("334155"),
  node-corner-radius: 4pt,
  node-inset: 6pt,
  edge-stroke: rgb("334155"),
)

#title[产品设计报告 · bibtex-acquirer]
#subtitle[版本 0.1 · 2026-01-28]

= 概述
bibtex-acquirer 面向本地 LaTeX 写作场景，解决「只知道标题，获取 BibTeX 繁琐」的问题。
核心路径是：标题检索 -> 候选选择 -> DOI 或 arXiv 获取 BibTeX -> 输出到 .bib / 剪贴板。

= 目标与边界
- 目标: 快速、可交互、可脚本化地获取权威 BibTeX。
- 非目标: 取代文献管理器; 进行全文管理或引用格式转换。

= 系统架构
#diagram(
  ..boxstyle,
  spacing: (3.2em, 2.6em),
  node((0, 0), [CLI / TUI]),
  node((2, 0), [core.py]),
  node((4, 0), [Output\n.bib / clipboard / stdout]),
  node((2, -1.8), [Crossref API]),
  node((3.4, -1.8), [OpenAlex API]),
  node((4.8, -1.8), [arXiv API]),
  node((5.8, 0), [doi.org / arXiv BibTeX]),
  edge((0, 0), (2, 0), "-|>"),
  edge((2, 0), (4, 0), "-|>"),
  edge((2, 0), (2, -1.8), "-|>"),
  edge((2, 0), (3.4, -1.8), "-|>"),
  edge((2, 0), (4.8, -1.8), "-|>"),
  edge((2, 0), (5.8, 0), "-|>"),
  edge((5.8, 0), (4, 0), "-|>"),
)

= 数据流向
#diagram(
  ..boxstyle,
  spacing: (2.6em, 2.4em),
  node((0, 0), [输入\n标题 / DOI]),
  node((2, 0), [检索\nCrossref / OpenAlex / arXiv]),
  node((4, 0), [去重 + 选择]),
  node((4, 1.8), [获取 BibTeX\n(doi.org / arXiv)]),
  node((2, 1.8), [预览 + 确认]),
  node((0, 1.8), [输出\n.bib / clipboard / stdout]),
  edge((0, 0), (2, 0), "-|>"),
  edge((2, 0), (4, 0), "-|>"),
  edge((4, 0), (4, 1.8), "-|>"),
  edge((4, 1.8), (2, 1.8), "-|>"),
  edge((2, 1.8), (0, 1.8), "-|>"),
)

= 设计思想与关键取舍
- 标题优先: 用户真实场景是只知道标题，因此检索入口以标题为主。
- DOI 优先: 获取 BibTeX 的权威来源是 DOI 解析服务，降低格式漂移。
- 多源检索 + 单源输出: 提高召回率的同时保持输出可信度。
- TUI 而非 GUI: 贴合开发者工作流，速度快、可脚本化。

= 方案对比
#tablex(
  columns: (2.6cm, 5.7cm, 6.2cm),
  align: (left, left, left),
  header-rows: 1,
  [方案],
  [采用它的好处],
  [不采用的原因],
  [Google Scholar 自动化],
  [覆盖面广、结果直观],
  [无官方 API、自动化不稳定且容易受限],
  [文献管理器 (Zotero/JabRef)],
  [功能完整、适合长期管理],
  [依赖 GUI/插件，CLI 场景不够轻量],
  [只用 DOI 工具],
  [实现简单、准确度高],
  [用户常只有标题，入口不匹配],
  [单一检索源],
  [实现最简单],
  [召回率不足、错过无 DOI 或录入滞后的条目],
)

= 可靠性与风险
- 可靠性: DOI 优先保证 BibTeX 来源权威; 多源检索降低漏检。
- 风险: 元数据可能不一致; 期刊版本与预印本版本存在差异。
- 缓解: 交互选择 + 预览确认; 默认只写入确认后的条目。

= 未来可优化方向
- 格式化输出
- 增加输出方式选择的 ui 选项, 如果选择写入，则把 BibTeX key 自动复制到 clipboard
- 增加 citation 显示和期刊级别：期刊来源 JCR分区，中科院分区或者中科院会议/学术届评价等级
- 增加更详细的显示：例如选定条目后可以按s键显示详情
- 标题相似度排序 + 年份/作者加权
- 追加 Semantic Scholar / PubMed 作为可选源
- 批量模式: 标题列表或文件导入
- 本地缓存: 减少重复检索
- 更强去重: 标题+作者+年份多因子
- 更丰富 TUI: 详情预览、快捷键、主题
