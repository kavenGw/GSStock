---
name: stock-research-remote
description: 从本机触发 GitHub Actions 远程跑 stock-research，并把结果分支取回合并。用法：/stock-research-remote <投研请求>，或 /stock-research-remote 取回 [run_id]。
argument-hint: "<投研请求> | 取回 [run_id]"
disable-model-invocation: true
---

# stock-research-remote

参数：$ARGUMENTS

分析在 `.github/workflows/stock-research.yml` 里跑，本机只负责触发、等待、取回。不要在本机自己做分析。
参数以「取回」开头 → 直接到「取回」；参数为空 → 问要分析什么。

## 触发

1. **公开性检查**：仓库、日志与结果分支都是公开的。请求里有持仓数量、成本、账户或付费研报原文时，先停下让用户删减。
   本机文件路径 runner 读不到，改用 URL 或把必要文字放进请求（上限约 6 万字符）。
2. runner 用的是远端 main。`git fetch origin` 后若 `git log origin/main..main` 非空，告诉用户这些提交不会参与分析，问是否先推送。
3. 用 Write 把请求原文写入 `.omc/artifacts/remote-request-<tag>.txt`，`<tag>` 取 `YYYYMMDD-HHMMSS`，然后：

```bash
gh workflow run stock-research.yml --ref main -F request=@.omc/artifacts/remote-request-<tag>.txt -f tag=<tag>
gh run list --workflow stock-research.yml --limit 10 --json databaseId,displayTitle,url --jq '.[] | select(.displayTitle | endswith("<tag>"))'
```

   查不到就隔几秒再查一次；不要重复触发，每次都消耗订阅额度。
4. 把运行链接给用户，再用 `run_in_background` 执行 `gh run watch <run_id> --exit-status --interval 60 > /dev/null`，完成后自动进入「取回」。
   会话中途关闭不影响远程运行，之后用「取回」即可。

## 取回

1. 没给 run_id 就取 `gh run list --workflow stock-research.yml --limit 5` 里最近完成的一次。还在运行就报告状态并结束。
2. 读总结：`gh run download <run_id> -n result -D .omc/artifacts/remote-<run_id>`，看 `summary.md`。
   运行失败时用 `gh run view <run_id> --log-failed` 说明原因；失败的运行也可能留有部分结果。
3. `git fetch origin`。没有 `origin/research/<run_id>` 分支说明没有提交，报告后结束。
4. 审查 `git diff --stat origin/main...origin/research/<run_id>`：
   - 出现 `docs/stock-analytics/` 和 `.claude/skills/stock-research/references/timing-baseline.md` 以外的文件 → 不合并，报告用户。
   - 有 `WIP:` 提交 → 说明分析没有正常收尾，先报告用户。
5. 向用户汇报结论、数据缺口、待确认事项和改动文件，**用户同意后**才合并。

## 合并

1. 当前须在 `main` 且要改的文件没有未提交改动，否则停下说明。
2. `git merge --ff-only origin/main`，再 `git merge --no-edit origin/research/<run_id>`。本机 main 与远端分叉时停下问用户。
   `valuations.yaml` 冲突时保留双方条目；其他冲突报告用户。
3. 跑 `python scripts/lint_docs_frontmatter.py` 与 `python scripts/lint_docs_refs.py`，都须 exit 0。
4. 推送 main、删除远端 `research/<run_id>` 分支，都要先得到用户同意。

## 首次配置

触发时报 workflow 不存在 → 工作流尚未推送到 main。运行时报认证失败 → 让用户在自己的终端执行，令牌不要贴进对话：

```bash
claude setup-token
gh secret set CLAUDE_CODE_OAUTH_TOKEN -R kavenGw/GSStock
```
