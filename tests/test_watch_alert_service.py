from datetime import datetime, timedelta
from app.services.watch_alert_service import WatchAlertService


def _fresh_service():
    # 重置单例状态，避免测试间污染
    svc = WatchAlertService()
    svc._price_ring = {}
    svc._momentum_cooldown = {}
    svc._fired = {}
    svc._prev_prices = {}
    svc._prev_ma_side = {}
    svc._intraday_extremes = {}
    svc._extreme_cooldown = {}
    svc._last_trading_date = datetime.now().strftime('%Y-%m-%d')
    return svc


def test_momentum_fires_on_fast_rise():
    svc = _fresh_service()
    now = datetime.now()
    # 手动灌入 3 分钟前的旧价
    from collections import deque
    svc._price_ring['603626'] = deque([(now - timedelta(minutes=3), 30.0)], maxlen=5)
    sigs = svc._check_intraday_momentum('603626', '科森科技', {'current_price': 30.6})  # +2%
    assert len(sigs) == 1
    assert sigs[0].data['alert_type'] == 'intraday_momentum'
    assert sigs[0].data['direction'] == 'up'


def test_momentum_silent_below_threshold():
    svc = _fresh_service()
    now = datetime.now()
    from collections import deque
    svc._price_ring['603626'] = deque([(now - timedelta(minutes=3), 30.0)], maxlen=5)
    sigs = svc._check_intraday_momentum('603626', '科森科技', {'current_price': 30.2})  # +0.67%
    assert sigs == []


def test_momentum_cooldown_dedup():
    svc = _fresh_service()
    now = datetime.now()
    from collections import deque
    svc._price_ring['603626'] = deque([(now - timedelta(minutes=3), 30.0)], maxlen=5)
    first = svc._check_intraday_momentum('603626', '科森科技', {'current_price': 30.6})
    second = svc._check_intraday_momentum('603626', '科森科技', {'current_price': 30.7})
    assert len(first) == 1 and second == []  # cooldown 内不重复


def test_momentum_ring_maxlen():
    svc = _fresh_service()
    for i in range(8):
        svc._check_intraday_momentum('603626', '科森科技', {'current_price': 30.0 + i * 0.01})
    assert len(svc._price_ring['603626']) == 5


def _sr_params():
    return {'support_levels': [59.54, 55.0], 'resistance_levels': [63.75]}


def test_support_break_requires_crossing_from_above():
    # 通富微电场景：盘前分析给的"支撑"高于开盘价，股价一路上涨靠近该位，不应报跌破
    svc = _fresh_service()
    svc._prev_prices = {'002156': 58.9}
    sigs = svc._check_support_resistance('002156', '通富微电', 59.26, _sr_params())
    assert sigs == []


def test_support_break_fires_when_falling_through():
    svc = _fresh_service()
    svc._prev_prices = {'002156': 59.8}
    sigs = svc._check_support_resistance('002156', '通富微电', 59.26, _sr_params())
    assert len(sigs) == 1
    assert sigs[0].data['direction'] == 'support_break'


def test_resistance_break_requires_crossing_from_below():
    svc = _fresh_service()
    svc._prev_prices = {'002156': 64.5}
    sigs = svc._check_support_resistance('002156', '通富微电', 63.9, _sr_params())
    assert sigs == []


def test_support_test_from_above_still_fires():
    svc = _fresh_service()
    svc._prev_prices = {'002156': 60.5}
    sigs = svc._check_support_resistance('002156', '通富微电', 59.7, _sr_params())
    assert len(sigs) == 1
    assert sigs[0].data['direction'] == 'support_hold'


def test_no_break_without_prev_price():
    svc = _fresh_service()
    svc._prev_prices = {}
    sigs = svc._check_support_resistance('002156', '通富微电', 59.26, _sr_params())
    assert sigs == []


def _run(svc, price, params, prev_close=None, elapsed=60):
    signals = svc.check_alerts(
        {'2631.HK': {'current_price': price, 'prev_close': prev_close}}, {'2631.HK': '天岳先进'},
        alert_params_map={'2631.HK': params},
        trading_minutes={'2631.HK': {'elapsed': elapsed, 'total': 330}})
    return [s.title.split(') ', 1)[1] for s in signals
            if s.data['alert_type'] not in ('intraday_extreme', 'intraday_momentum')]


TARGET = {'target_prices': [{'price': 36.34, 'direction': 'below'}]}


def test_target_already_beyond_does_not_fire():
    # 截图场景：昨收 33.80 本就低于 36.34
    svc = _fresh_service()
    assert _run(svc, 34.68, TARGET, prev_close=33.80, elapsed=0) == []
    assert _run(svc, 34.70, TARGET, prev_close=33.80) == []


def test_target_direction_follows_crossing_once_per_direction():
    svc = _fresh_service()
    out = [_run(svc, p, TARGET) for p in (36.0, 36.5, 36.0, 36.5, 36.0)]
    assert out == [[], ['突破目标 36.34'], ['跌破目标 36.34'], [], []]


def test_opening_gap_uses_prev_close():
    svc = _fresh_service()
    assert _run(svc, 37.0, TARGET, prev_close=33.80, elapsed=0) == ['突破目标 36.34']


def test_midday_start_does_not_replay_crossing():
    svc = _fresh_service()
    assert _run(svc, 37.0, TARGET, prev_close=33.80, elapsed=60) == []


def test_target_duplicating_sr_level_is_dropped():
    svc = _fresh_service()
    params = {**TARGET, 'resistance_levels': [36.4]}
    _run(svc, 36.0, params)
    assert _run(svc, 37.0, params) == ['突破阻力 36.40']


def test_break_fires_after_test_and_beyond_tolerance():
    svc = _fresh_service()
    params = {'resistance_levels': [100.0], 'support_levels': [90.0]}
    out = [_run(svc, p, params) for p in (98.0, 99.7, 102.0, 99.7, 102.0, 89.0)]
    assert out == [[], ['测试阻力 100'], ['突破阻力 100'], [], [], ['跌破支撑 90']]


def test_prev_price_survives_missing_tick():
    svc = _fresh_service()
    _run(svc, 36.0, TARGET)
    svc.check_alerts({}, {})
    assert _run(svc, 36.5, TARGET) == ['突破目标 36.34']


def test_ma_and_volume_wording():
    svc = _fresh_service()
    params = {'ma_levels': {'ma5': 20.5}}
    _run(svc, 20.0, params)
    assert _run(svc, 21.0, params) == ['上穿 MA5 20.50']
    sig = svc._check_volume_anomaly('603626', '科森科技', {'volume': 1000},
                                    {'volume_baseline': 1000}, {'elapsed': 120, 'total': 240})
    assert sig[0].title.endswith('放量 2.0x 日均')
