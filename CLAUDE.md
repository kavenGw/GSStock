# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

个人股票管理工具（Flask + SQLAlchemy + SQLite + akshare/yfinance + 智谱GLM/Gemini + APScheduler），OCR 识别用 RapidOCR(ONNX)，行情补充数据源 同花顺 / Twelve Data / Polygon / Webull（美股盘前盘后，无需 key）/ 币安永续（暗盘合约行情），可选 PyTorch（`app/ml/` AI 走势预测，未安装自动跳过）。
管理多个证券账户的持仓情况，支持上传持仓截图自动识别、多账户合并、操作建议记录。
访问地址：http://127.0.0.1:5000

**通用约定**：响应中文；不写多余注释；不写 backup 文件（git 留痕足够）；所有 git/cargo/npm/pytest 命令前加 `rtk`，链式 `&&` 中也要。

**表格一律可排序**：新增或改动任何页面的数据表格都要支持点击表头排序（空值沉底 + 箭头指示 + 中文 `localeCompare`），细则与参考实现见 `.claude/rules/frontend.md`。

**投研 skill 路由**：个股/持仓/板块投研一律走本仓 skill（`stock-research`（深度分析/财报/新闻影响/会议纪要四模式自动路由）/ `buffett` / `analyze-category` / `portfolio-init` / `portfolio-rebalance` / `liquidation-strategy`）。全局插件 `equity-research` / `investment-banking` / `private-equity` 面向卖方/PE 工作流，**不适用于本仓**，勿因"分析某股"等模糊请求误触发。

## 常用命令

```bash
# 单测（UTF-8 编码；用到 `app_client` 的测试会走 create_app 并启动调度器）—— env 赋值必须在 rtk 之前
PYTHONIOENCODING=utf-8 rtk python -m pytest tests/ -v
# 只读 DB 巡检（不走 create_app —— 会启动全部调度任务 + crawl4ai + LLM）
PYTHONIOENCODING=utf-8 python -c "import sqlite3; c=sqlite3.connect('data/stock.db').cursor(); c.execute('SELECT ...'); ..."
```

## Rules（`dev-environment.md` 每次会话自动加载；其余带 `paths`，读到匹配文件时自动加载，尚未触发而任务相关时再手动 Read）

- `.claude/rules/stock-data-cache.md` — 缓存/统一数据API/Volume/SmartCacheStrategy/A股特征 — 改 services/ fetcher 或调缓存前
- `.claude/rules/stock-data-model.md` — schema/Stock表/seeds/多账户合并/OCR入库/双DB/代码配置 — 改 schema 或写入库逻辑前
- `.claude/rules/data-fetch-conventions.md` — akshare/腾讯HTTP/yfinance港股/PDF/A+H市值自洽校验 — 写新取数脚本前
- `.claude/rules/notifications.md` — Slack频道/盯盘告警7类格式/排版/失败语义二分/推送去重 — 改推送前
- `.claude/rules/news-and-research.md` — 新闻轮询/公司/华尔街/野村/博客/Trending/Release(GITHUB_RELEASE_REPOS) — 调轮询或加新源前
- `.claude/rules/esports.md` — NBA/LoL/worldcup(已结束待删) 推送 + 失败重试队列 — 改 esports_service.py 前
- `.claude/rules/watch.md` — 盯盘前端架构 + 美股扩展时段取价（Webull/币安/退避）+ AI 分析调度 — 改 watch 模块前
- `.claude/rules/frontend.md` — 表格排序等前端通用约定 — 改任何模板/静态 JS 前
- `.claude/rules/supply-chain.md` — 产业链图谱 SUPPLY_CHAIN_GRAPHS + tag 同步 — 改 supply_chain.py 或加图谱前
- `.claude/rules/docs-conventions.md` — docs目录/frontmatter/lint/related_docs/sector归属 — 写分析文档、改 frontmatter、跑 lint 前
- `.claude/rules/portfolio-valuations.md` — portfolio-init/rebalance/valuations页/A+H口径铁律 — 跑 portfolio 或改 RebalanceConfig 前
- `.claude/rules/dev-environment.md` — Windows编码/heredoc/create_app副作用/commit协议(并行session抢index)/测试布局 — 跑脚本或提 commit 前
- `.claude/rules/llm.md` — 智谱/Gemini/llama-server 环境变量 — 改 llm/ 前

