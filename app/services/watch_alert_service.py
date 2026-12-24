"""盯盘告警服务 — 7种检测器 + 日级去重"""
import logging
import os
from datetime import datetime, timedelta

from app.services.watch_signal_pipeline import fmt_price
from app.strategies.base import Signal

logger = logging.getLogger(__name__)


class WatchAlertService:

    LEVEL_TOLERANCE = 0.005
    OPENING_BASELINE_MINUTES = 5

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._fired = {}
            cls._instance._intraday_extremes = {}
            cls._instance._prev_prices = {}
            cls._instance._prev_ma_side = {}
            cls._instance._extreme_cooldown = {}
            cls._instance._price_ring = {}
            cls._instance._momentum_cooldown = {}
            cls._instance._last_trading_date = None
        return cls._instance

    def _reset_if_new_day(self):
        today = datetime.now().strftime('%Y-%m-%d')
        if self._last_trading_date != today:
            self._fired = {}
            self._intraday_extremes = {}
            self._prev_prices = {}
            self._prev_ma_side = {}
            self._extreme_cooldown = {}
            self._price_ring = {}
            self._momentum_cooldown = {}
            self._last_trading_date = today

    def _has_fired(self, key: str) -> bool:
        today = datetime.now().strftime('%Y-%m-%d')
        return key in self._fired.get(today, set())

    def _mark_fired(self, key: str):
        today = datetime.now().strftime('%Y-%m-%d')
        self._fired.setdefault(today, set()).add(key)

    def _make_signal(self, name: str, code: str, title: str, data: dict) -> Signal:
        return Signal(
            strategy='watch_alert',
            priority='HIGH',
            title=f'{name}({code}) {title}',
            detail='',
            data={'stock_code': code, **data},
        )

    def check_alerts(self, prices: dict, name_map: dict,
                     alert_params_map: dict = None,
                     td_results: dict = None,
                     trading_minutes: dict = None) -> list[Signal]:
        """主检测入口

        prices: {code: {current_price, change_percent, volume, high, low, ...}}
        name_map: {code: stock_name}
        alert_params_map: {code: {target_prices, change_threshold_pct, volume_baseline, volume_anomaly_ratio, support_levels, resistance_levels, ma_levels}}
        td_results: {code: {direction, count, completed}} 或 None
        trading_minutes: {code: {elapsed, total}} 或 None
        """
        self._reset_if_new_day()
        alert_params_map = alert_params_map or {}
        td_results = td_results or {}
        trading_minutes = trading_minutes or {}
        signals = []

        for code, data in prices.items():
            curr = data.get('current_price')
            if not curr:
                continue
            name = name_map.get(code, code)
            params = alert_params_map.get(code, {})
            self._seed_prev_price(code, data, trading_minutes.get(code))

            signals.extend(self._check_intraday_extreme(code, name, data))
            signals.extend(self._check_intraday_momentum(code, name, data))

            td = td_results.get(code)
            if td:
                signals.extend(self._check_td_sequential(code, name, curr, td))

            if not params:
                continue
            signals.extend(self._check_target_price(code, name, curr, params))
            signals.extend(self._check_support_resistance(code, name, curr, params))
            signals.extend(self._check_ma_crossover(code, name, curr, params))
            signals.extend(self._check_volume_anomaly(code, name, data, params, trading_minutes.get(code)))

        self._prev_prices.update(
            {c: p['current_price'] for c, p in prices.items() if p.get('current_price')})
        return signals

    def _check_intraday_extreme(self, code: str, name: str, data: dict) -> list[Signal]:
        signals = []
        curr = data.get('current_price')
        api_high = data.get('high')
        api_low = data.get('low')

        ext = self._intraday_extremes.get(code)
        if ext is None:
            self._intraday_extremes[code] = {
                'high': api_high if api_high and api_high > curr else curr,
                'low': api_low if api_low and api_low < curr else curr,
            }
            return signals

        if api_high and api_high > ext['high'] and api_high > curr:
            ext['high'] = api_high
        if api_low and api_low < ext['low'] and api_low < curr:
            ext['low'] = api_low

        cooldown_minutes = int(os.environ.get('WATCH_ALERT_COOLDOWN_MINUTES', '5'))
        now = datetime.now()

        if curr > ext['high']:
            level = ext['high']
            cooldown_key = f"extreme:{code}:high"
            last_fired = self._extreme_cooldown.get(cooldown_key)
            if not last_fired or now - last_fired >= timedelta(minutes=cooldown_minutes):
                signals.append(self._make_signal(name, code,
                    f'创日内新高，前高 {fmt_price(level)}',
                    {'alert_type': 'intraday_extreme', 'direction': 'high', 'level': level}))
                self._extreme_cooldown[cooldown_key] = now
            ext['high'] = curr

        if curr < ext['low']:
            level = ext['low']
            cooldown_key = f"extreme:{code}:low"
            last_fired = self._extreme_cooldown.get(cooldown_key)
            if not last_fired or now - last_fired >= timedelta(minutes=cooldown_minutes):
                signals.append(self._make_signal(name, code,
                    f'创日内新低，前低 {fmt_price(level)}',
                    {'alert_type': 'intraday_extreme', 'direction': 'low', 'level': level}))
                self._extreme_cooldown[cooldown_key] = now
            ext['low'] = curr

        return signals

    @staticmethod
    def _crossed(prev: float | None, curr: float, level: float) -> str | None:
        """上一价与现价分处价位两侧才算穿越，返回 up/down"""
        if prev is None:
            return None
        if prev <= level < curr:
            return 'up'
        if prev >= level > curr:
            return 'down'
        return None

    def _seed_prev_price(self, code: str, data: dict, minutes_info: dict = None):
        """当日首见：开盘初用昨收作基准（覆盖跳空），盘中启动则以现价为基准，避免重报早先的穿越"""
        if code in self._prev_prices:
            return
        just_opened = bool(minutes_info) and minutes_info.get('elapsed', 0) <= self.OPENING_BASELINE_MINUTES
        self._prev_prices[code] = (just_opened and data.get('prev_close')) or data['current_price']

    def _check_target_price(self, code: str, name: str, curr: float, params: dict) -> list[Signal]:
        signals = []
        prev = self._prev_prices.get(code)
        sr_levels = [l for key in ('support_levels', 'resistance_levels') for l in params.get(key, []) if l]

        for tp in params.get('target_prices', []):
            price = tp.get('price')
            if not price:
                continue
            if any(abs(price - l) / l <= self.LEVEL_TOLERANCE for l in sr_levels):
                continue
            crossed = self._crossed(prev, curr, price)
            if not crossed:
                continue
            key = f"target:{code}:{price}:{crossed}"
            if self._has_fired(key):
                continue
            label, direction = ('突破目标', 'above') if crossed == 'up' else ('跌破目标', 'below')
            signals.append(self._make_signal(name, code,
                f'{label} {fmt_price(price)}',
                {'alert_type': 'target_price', 'direction': direction, 'level': price}))
            self._mark_fired(key)
        return signals

    def _check_support_resistance(self, code: str, name: str, curr: float, params: dict) -> list[Signal]:
        signals = []
        prev = self._prev_prices.get(code)
        sides = (
            ('support', '支撑', '跌破', 'down', 'support_break', 'support_hold',
             sorted((l for l in params.get('support_levels', []) if l), reverse=True)),
            ('resistance', '阻力', '突破', 'up', 'resistance_break', 'resistance_test',
             sorted(l for l in params.get('resistance_levels', []) if l)),
        )

        for side, noun, break_verb, break_dir, break_type, test_type, levels in sides:
            for level in levels:
                break_key = f"sr:{code}:{side}:{level}:break"
                test_key = f"sr:{code}:{side}:{level}:test"
                if self._crossed(prev, curr, level) == break_dir:
                    if self._has_fired(break_key):
                        continue
                    verb, alert_type = break_verb, break_type
                    self._mark_fired(break_key)
                else:
                    on_test_side = curr >= level if side == 'support' else curr <= level
                    if not on_test_side or abs(curr - level) / level > self.LEVEL_TOLERANCE:
                        continue
                    if self._has_fired(test_key) or self._has_fired(break_key):
                        continue
                    verb, alert_type = ('触及' if curr == level else '测试'), test_type
                    self._mark_fired(test_key)
                signals.append(self._make_signal(name, code,
                    f'{verb}{noun} {fmt_price(level)}',
                    {'alert_type': alert_type, 'direction': alert_type, 'level': level}))
        return signals

    def _check_ma_crossover(self, code: str, name: str, curr: float, params: dict) -> list[Signal]:
        signals = []
        ma_levels = params.get('ma_levels', {})
        if not ma_levels:
            return signals

        prev_sides = self._prev_ma_side.get(code, {})
        curr_sides = {}

        for ma_type, ma_val in ma_levels.items():
            if not ma_val:
                continue
            side = 'above' if curr > ma_val else 'below'
            curr_sides[ma_type] = side

            prev_side = prev_sides.get(ma_type)
            if prev_side is None:
                continue
            if side == prev_side:
                continue

            direction = 'up' if side == 'above' else 'down'
            key = f"ma:{code}:{ma_type}:{direction}"
            if self._has_fired(key):
                continue

            label = '上穿' if direction == 'up' else '下穿'
            signals.append(self._make_signal(name, code,
                f'{label} {ma_type.upper()} {fmt_price(ma_val)}',
                {'alert_type': 'ma_crossover', 'ma_type': ma_type, 'direction': direction, 'level': ma_val}))
            self._mark_fired(key)

        self._prev_ma_side[code] = curr_sides
        return signals

    # 成交量异动比率上限，超过此值视为数据异常而非真实异动
    VOLUME_RATIO_CAP = 50.0

    INTRADAY_MOMENTUM_WINDOW_MIN = 3
    INTRADAY_MOMENTUM_PCT = 1.5

    def _check_volume_anomaly(self, code: str, name: str, data: dict, params: dict,
                               minutes_info: dict = None) -> list[Signal]:
        signals = []
        baseline = params.get('volume_baseline', 0)
        ratio = params.get('volume_anomaly_ratio', 2.0)
        volume = data.get('volume')

        if not volume or not baseline:
            key = f"volume_missing:{code}"
            if not self._has_fired(key):
                missing = []
                if not volume:
                    missing.append('实时成交量')
                if not baseline:
                    missing.append('日均基准量')
                logger.warning(f"[盯盘告警] {name}({code}) 成交量数据缺失: {', '.join(missing)}")
                self._mark_fired(key)
            return signals
        if not minutes_info:
            return signals

        elapsed = minutes_info.get('elapsed', 0)
        total = minutes_info.get('total', 1)
        if elapsed <= 0 or total <= 0:
            return signals

        normalized = volume / (elapsed / total)
        actual_ratio = normalized / baseline

        if actual_ratio >= self.VOLUME_RATIO_CAP:
            logger.warning(f"[盯盘告警] {name}({code}) 成交量比率异常 {actual_ratio:.1f}x (>{self.VOLUME_RATIO_CAP}x)，"
                           f"疑似数据单位不一致，跳过告警 (实时={volume:,}, 归一化={int(normalized):,}, 基准={int(baseline):,})")
            return signals

        if normalized >= baseline * ratio:
            key = f"volume:{code}"
            if not self._has_fired(key):
                signals.append(self._make_signal(name, code,
                    f'放量 {actual_ratio:.1f}x 日均',
                    {'alert_type': 'volume_anomaly', 'normalized_volume': normalized, 'baseline': baseline}))
                self._mark_fired(key)
        return signals

    def _check_intraday_momentum(self, code: str, name: str, data: dict) -> list[Signal]:
        from collections import deque
        signals = []
        curr = data.get('current_price')
        if curr is None:
            return signals

        now = datetime.now()
        ring = self._price_ring.setdefault(code, deque(maxlen=5))

        ref_px = None
        window_sec = self.INTRADAY_MOMENTUM_WINDOW_MIN * 60 + 5
        for ts, px in ring:
            if (now - ts).total_seconds() <= window_sec:
                ref_px = px
                break
        ring.append((now, curr))

        if not ref_px or ref_px == curr:
            return signals

        change_pct = (curr - ref_px) / ref_px * 100
        if abs(change_pct) < self.INTRADAY_MOMENTUM_PCT:
            return signals

        direction = 'up' if change_pct > 0 else 'down'
        cooldown_key = f'momentum:{code}:{direction}'
        last = self._momentum_cooldown.get(cooldown_key)
        cooldown_min = int(os.environ.get('WATCH_ALERT_COOLDOWN_MINUTES', '5'))
        if last and now - last < timedelta(minutes=cooldown_min):
            return signals

        label = '急拉' if direction == 'up' else '急跌'
        signals.append(self._make_signal(name, code,
            f'{self.INTRADAY_MOMENTUM_WINDOW_MIN}分钟{label} {change_pct:+.1f}%',
            {'alert_type': 'intraday_momentum', 'direction': direction, 'change_pct': change_pct}))
        self._momentum_cooldown[cooldown_key] = now
        return signals

    def _check_td_sequential(self, code: str, name: str, curr: float, td: dict) -> list[Signal]:
        signals = []
        count = td.get('count', 0)
        direction = td.get('direction')
        completed = td.get('completed', False)
        if not completed or count != 9 or not direction:
            return signals

        key = f"td:{code}:{direction}"
        if self._has_fired(key):
            return signals

        label = '买入' if direction == 'buy' else '卖出'
        signals.append(self._make_signal(name, code,
            f'TD九转{label}信号',
            {'alert_type': 'td_sequential', 'direction': direction, 'count': 9}))
        self._mark_fired(key)
        return signals
