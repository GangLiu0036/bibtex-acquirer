# bibtex-acquirer (bxa)

用论文标题检索（Crossref + arXiv + OpenAlex），交互选择后自动写入 `.bib`。

## 安装

```bash
pip install -e .
```

## 用法

```bash
# 基本用法：搜索标题并写入 references.bib
bxa "Attention Is All You Need"

# 指定输出 .bib
bxa "Attention Is All You Need" --bib ./paper.bib

# 自动选择第一条（非交互）
bxa "Attention Is All You Need" --non-interactive

# 只打印，不写文件
bxa "Attention Is All You Need" --dry-run
```

## 交互模式（TUI）

```bash
# 启动交互界面
bxa-ui

# 输出到剪贴板
bxa-ui --output clipboard

# 输出到指定 .bib
bxa-ui --output bib --bib ./paper.bib

# 关闭确认提示
bxa-ui --no-confirm
```

## 参数

- `--limit` 每个来源的最大结果数（默认 5）
- `--no-crossref` / `--no-arxiv` / `--no-openalex` 禁用某个数据源
- `--mailto` 传给 Crossref 的邮箱（也可用环境变量 `CROSSREF_MAILTO`）
- `--timeout` HTTP 超时（秒）
- `--output` 仅交互模式可用：`bib` / `clipboard` / `stdout`
- `--no-confirm` 仅交互模式可用：跳过写入/复制前确认

## 去重规则

- 若新条目有 DOI，优先用 DOI 去重
- 若无 DOI，用 BibTeX key 去重

## 说明

- Crossref / OpenAlex 负责标题检索并返回候选；最终 BibTeX 通过 DOI 获取
- arXiv 作为标题检索备用，并可直接获取 arXiv BibTeX

## License

Apache License 2.0. See `LICENSE`.

## TODO

- [ ] 格式化输出
- [ ] 增加输出方式选择的 ui 选项, 如果选择写入，则把 BibTeX key 自动复制到 clipboard
- [ ] 增加 citation 显示和期刊级别：期刊来源 JCR分区，中科院分区或者中科院会议/学术届评价等级
- [ ] 增加更详细的显示：例如选定条目后可以按s键显示详情
- [ ] 更智能排序：标题相似度 + 年份/作者加权
- [ ] 增加来源：Semantic Scholar / PubMed 等可选开关
- [ ] 批量模式：一次输入多条标题或从文件导入
- [ ] 缓存：本地缓存检索结果/DOI，减少重复请求
- [ ] 更强去重：基于规范化标题+作者+年份的二次去重
- [ ] 更好的 TUI：详情预览窗口、键盘快捷键、自定义主题
