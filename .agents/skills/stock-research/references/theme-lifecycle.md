# 主题档生命周期（`themes/`，四种模式通用）

年龄 = 今天 − frontmatter `date`（自然日），与修改时间无关。阈值真源：`scripts/_docs_schema.py` 的
`THEME_FREEZE_DAYS` / `THEME_DELETE_DAYS`。不设豁免：要长期保留的机理/板块底稿写进 `comps/` 或 `cross-sector/`。

| 年龄 | 状态 | 能做什么 |
|---|---|---|
| ≤30 天 | 活跃 | 正常更新、引用、补反向链；同一事件的后续新闻更新原档，**`date` 不改** |
| 31–90 天 | 冻结 | 正文、结论、note 一律不改；只允许被链档搬迁/删除时机械修 `path` 或摘条目。可读作背景，但**不新增指向它的链接**，有用的事实写进正文并注明原始出处。refs lint 已豁免其对称检查。同一事件有后续 → 新建一份，开头一两句交代前情，不链旧档 |
| >90 天 | 删除 | 由下面的收尾清理自动删，不逐次问用户 |

## 收尾清理（控制者本人，本任务 commit 之后）

每次写档任务收尾都跑；没写档的早退（如模式 3 不达建档门槛）不跑。

```bash
PYTHONIOENCODING=utf-8 python scripts/prune_themes.py --apply
```

输出「无过期主题档」即结束。有清理则：

1. 双 lint exit 0（`lint_docs_frontmatter.py`、`lint_docs_refs.py`）。
2. `git grep -nF "<被删档名>" -- app .claude .agents`，有命中就改掉。
3. 单独提交，不与本任务 commit 混：
   `git add --pathspec-from-file=.omc/artifacts/prune_themes_paths.txt && git commit -F .git/MSG-prune-themes-<日期>.txt`
4. 汇报加一行「已清理 N 份过期主题档：…」；`SKIP` 的（引用方有未提交改动）一并列出，下次收尾自动重试。

## 「未消化事件（原主题档已清理）」小节

theme `date` 晚于个股档 `conviction_date` 的结论，清理时转成纯文本行留在 `events.md`（平铺档在自身末尾）。
模式 1/2 开工时把这些行与 `events.md` 的未消化条目一起交给 A2（模式 2 交给采证路）逐条核实；
该股重估完成后，控制者在收尾提交前**删掉整个小节**。
