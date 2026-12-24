---
paths:
  - "app/services/notification.py"
  - "app/services/watch_alert_service.py"
  - "app/services/esports*"
  - "app/strategies/**"
---
# Slack 推送、告警格式与推送语义

> **何时读**：改 notification.py、新增推送策略、改告警格式/排版、调频道路由、改 `_fetch_*` 失败语义或新闻去重

## 频道路由（`SLACK_BOT_TOKEN`，常量在 `app/config/notification_config.py`）

| 频道 | 内容 |
|------|------|
| `news` | 每日简报、预警、公司新闻、兴趣新闻 |
| `news_watch` | 盯盘实时分析（含盘中成交量告警）、简报盯盘部分 |
| `news_daily` | 每日持仓概览、市场行情与数据、调度器失败告警、收盘成交量扫描报错 |
| `news_insight` | 今日核心观点（含操作建议；不含持仓，持仓数据不喂 GLM）、收盘成交量异动（`volume_alert`） |
| `news_operation` | 清仓策略、操作计划 |
| `news_research` | 投行观点 / 野村研报 |
| `news_ai_tool` | GitHub Release / Trending / 博客 |
| `news_nba` / `news_lol` / `news_worldcup` | 赛事 |

## 盯盘告警格式

信号行写「动作 + 价位」，不重复现价（首行已有）；价格统一走 `fmt_price`：

| 类型 | 示例 |
|------|------|
| 盘中极值 | `创日内新高，前高 25.50` / `创日内新低，前低 25.50` |
| 目标价 | `突破目标 36.34` / `跌破目标 36.34` |
| 支撑阻力 | `突破阻力 37.14` / `跌破支撑 25` / `测试支撑 25` / `触及阻力 37.14` |
| 均线穿越 | `上穿 MA5 20.50` / `下穿 MA5 20.50` |
| 动量 | `3分钟急拉 +1.8%` / `3分钟急跌 -1.8%` |
| 成交量异动 | `放量 2.0x 日均` |
| TD九转 | `TD九转买入信号` |

- **突破/跌破必须真正穿越**：目标价与支撑/阻力共用 `_crossed`（上一价与现价分处两侧），不限 0.5% 容差；「测试/触及」才用容差，且与突破分开去重（共用 key 会让先到的 LOW 测试静默掉真突破）。同价位同方向每日一次。
- **目标价不信 LLM 的 `direction`**（常写反），方向由穿越决定；与支撑/阻力相距 0.5% 内的目标价剔除。
- **当日首见基准**：开盘 5 分钟内用 `prev_close`（覆盖跳空），之后启动用现价，盘中重启不重报也不补报停机期间的穿越。
- 检测器在 `watch_alert_service.py`（7 种：极值/目标价/支撑阻力/均线/成交量/TD九转/动量）；`notification.py` 的 `dispatch_signal()` 按 direction 路由 emoji（🔴=up/buy/resistance_break，🟢=down/sell/support_break）。
- **合并推送**：`watch_alert` 经 `WatchSignalPipeline` 按股合并 → `push_watch_alerts()` 同一 tick 合并一条（HIGH 在前、股间空行、无标题），超 `WATCH_ALERT_MAX_CHARS`(4000) 按股边界拆多条、不加序号；不跨 tick 攒批。每股首行 `*名称(代码)* 股价 fmt_pct`（颜色只表涨跌，信号方向靠文字；不显示优先级），主信号行 + 次信号 `  · ` + 上下文行 `阻力 X(+a%) | 支撑 Y(-b%) | 量比 Zx`（量比仅 ≥1.5x 或 ≤0.5x 且未触发放量信号时显示）。HIGH/MID 推送，LOW 只 debug log。
- 取价 `cache_only=True` + `price_freshness` 闸门（见 watch.md），无新鲜价整块不推，不降级推旧价。
- **盯盘区间统计**（每日推送，`news_watch`，先于 🔭 盯盘分析）：`format_watch_range_stats()` 取 `get_trend_data(days=60)` 再由 `watch_range_stats.py`（纯函数）截最近 7/30 个交易日（`days` 按自然日取数，直接传 30 只得 ~23 根）。标题 `📊 *盯盘区间统计*（截至 日期）`，按 A/港/韩/美 `'─' * 30` 分组，每股 `*名称(代码)* 当前 X` + `  · 7d/30d 高 | 低 | 均 | 位置`；均=VWAP（(H+L+C)/3 按量加权，缺量日跳过，全缺 `—`），位置=(当前−低)/(高−低) 不着色；不足窗口标 `30d(12日)`，K 线晚于该市场最近交易日标 `(截至 MM-DD)`。不依赖 LLM、不喂 GLM。
- **美股扩展时段异动** `push_extended_alerts(session, rows)`：标题 `🌙 *美股盘前异动*`/`🌙 *美股盘后异动*`/`🌑 *币安永续暗盘异动（24h）*`，条目 `  · *名称(代码)* $价格 fmt_pct`，一 tick 一条；未知 session 不推。触发与去重逻辑在 `watch_extended_alert` 策略（见 watch.md）。

## Slack 排版规范（所有 `format_*`，mrkdwn）

- 标题 `emoji + *粗体*`；多条目列表用 `'─' * 30` 分隔、条目名粗体、正文前空行、链接放末行；紧凑列表用 `  · ` 前缀、同类数据 ` | ` 一行。
- 大数千分位 `{:,}`，百分比带正负号。
- **涨跌着色**统一走 `NotificationService.fmt_pct(pct, digits=2, code=False, none='—')`：全局红涨绿跌不分市场（🔴/🟢/⚪平/`—` 无数据），色块紧贴百分比；Block Kit 传 `code=True`。**不着色**：ETF 溢价、ADR 溢价折价、距支撑/阻力距离、成交量倍数。一条目只出现一个色块。`📈` 仅作节标题；`📉` `▲` `▼` 已废弃。
- 避免同一信息重复出现、同一 emoji 表达不同含义。

## 失败语义与去重

- **`_fetch_*` 返回 None = 异常/重试耗尽，空 dict = API 成功但无数据**，上层据此区分「获取失败」vs「今日无内容」。异常分支必须 `logger.warning(..., exc_info=True)` 并含 `type(e).__name__` + 关键上下文（league_id / HTTP status / 响应片段）。
- **新闻多分支去重**：`InterestPipeline.process_new_items` 的 AI 公司识别与兴趣关键词两条 Slack 分支可同时命中同一 NewsItem，按 `NewsItem.id` 集合去重；新增推送路径并入该去重链。
