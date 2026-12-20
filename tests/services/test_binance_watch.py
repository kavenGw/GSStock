from datetime import datetime, timezone

import pytest

from app.strategies import binance_watch as module
from app.services.notification import NotificationService


@pytest.fixture
def env(monkeypatch):
    state = {'now': datetime(2026, 11, 22, 1, 0, tzinfo=timezone.utc).timestamp(),
             'ok': True, 'sent': [], 'blocks': [], 'rows': []}
    monkeypatch.setattr(module.time, 'time', lambda: state['now'])
    monkeypatch.setattr(module.binance_perpetual_service, 'refresh', lambda: None)
    monkeypatch.setattr(module.binance_perpetual_service, 'snapshot', lambda: {'data': state['rows']})

    def send(message, channel, blocks=None):
        state['sent'].append((message, channel))
        state['blocks'].append(blocks)
        return state['ok']

    monkeypatch.setattr(NotificationService, 'send_slack', staticmethod(send))
    state['strategy'] = module.BinanceWatchStrategy()
    state['rows'] = [{'symbol': 'NVDAUSDT', 'name': '英伟达', 'kind': '股票/ETF永续',
                      'available': True, 'price': 103, 'price_unit': 'USDT',
                      'mark_price': 103.1, 'funding_rate_pct': 0.01,
                      'change_pct': 2, 'change_15m_pct': None}]
    return state


def test_weekend_summary_uses_beijing_time_and_success_dedup(env):
    strategy = env['strategy']
    env['ok'] = False
    strategy.scan()
    assert strategy._summary_slot is None
    assert len(env['sent']) == 2
    assert env['blocks'][0][1]['type'] == 'table'
    assert env['blocks'][1] is None
    env['ok'] = True
    env['now'] += 60
    strategy.scan()
    strategy.scan()
    assert len(env['sent']) == 3
    text, channel = env['sent'][-1]
    assert channel == 'news_watch'
    assert '2026-11-22 09:01 北京时间' in text
    assert '英伟达 | NVDAUSDT | 103 USDT | — | +2.00% | 交易中' in text
    assert all(field not in text for field in ('资金费率', '标记', '股票/ETF永续', '15分钟'))
    env['now'] += 12 * 3600
    strategy.scan()
    assert len(env['sent']) == 4


@pytest.mark.parametrize('change', [3.1, -3.1])
def test_alert_cooldown_success_only_and_both_directions(env, change):
    env['now'] += 3600
    env['rows'][0]['change_15m_pct'] = change
    strategy = env['strategy']
    env['ok'] = False
    strategy.scan()
    assert not strategy._pushed
    env['ok'] = True
    strategy.scan()
    strategy.scan()
    assert len(env['sent']) == 2
    direction = '上涨' if change > 0 else '下跌'
    assert env['sent'][-1][0] == (
        f'*币安永续 · 15分钟{direction} {change:+.2f}%*\n'
        '*英伟达 · NVDAUSDT*\n最新价 103 USDT ｜24小时 +2.00%')
    env['now'] += 1799
    strategy.scan()
    assert len(env['sent']) == 2
    env['now'] += 1
    strategy.scan()
    assert len(env['sent']) == 3


def test_missing_stale_and_below_threshold_do_not_alert(env):
    env['now'] += 3600
    strategy = env['strategy']
    strategy.scan()
    env['rows'][0]['change_15m_pct'] = 2.99
    strategy.scan()
    env['rows'][0].update(available=False, change_15m_pct=30)
    strategy.scan()
    assert not env['sent']


def test_summary_marks_unavailable_quotes(env):
    env['rows'][0]['available'] = False
    env['strategy'].scan()
    assert '行情不可用' in env['sent'][0][0]
    row = env['blocks'][0][1]['rows'][1]
    assert [cell['text'] for cell in row[2:4]] == ['—', '—']


def test_summary_separates_symbols_and_preserves_quanto_unit(env):
    env['rows'].append(dict(env['rows'][0], name='小米', symbol='HK1810USDT',
                            price=35.2, price_hkd=35.2, price_unit='HKD（quanto）', change_pct=-1.2))
    env['strategy'].scan()
    text = env['sent'][0][0]
    assert '小米 | HK1810USDT | 35.2 HKD（quanto） | 35.20 | -1.20%' in text


def test_hkd_alert_and_summary_show_cached_rate(env):
    env['rows'][0].update(name='腾讯', symbol='TENCENTUSDT', underlying_type='HK_EQUITY',
                          price=65, price_hkd=507, hkd_rate=7.8, fx_cached=True, change_15m_pct=4)
    env['strategy'].scan()
    alert, summary = [message for message, _ in env['sent']]
    assert '最新价 65 USDT ｜港币价（HKD） 507.00' in alert
    assert '65 USDT | 507.00' in summary
    note = env['blocks'][1][-1]['elements'][0]['text']
    assert '（缓存） 1 USD ≈ 7.8000 HKD' in note
    assert alert.endswith(note) and summary.endswith(note)


def test_multiple_alerts_keep_direction_with_each_symbol(env):
    env['now'] += 3600
    env['rows'][0]['change_15m_pct'] = 3.74
    env['rows'].append(dict(env['rows'][0], name='智谱', symbol='ZHIPUSDT',
                            change_15m_pct=-4.2))
    env['strategy'].scan()
    text = env['sent'][0][0]
    assert '*币安永续 · 15分钟上涨 +3.74%*\n*英伟达 · NVDAUSDT*' in text
    assert '\n\n*币安永续 · 15分钟下跌 -4.20%*\n*智谱 · ZHIPUSDT*' in text
    assert set(env['strategy']._pushed) == {'NVDAUSDT', 'ZHIPUSDT'}


def test_table_failure_falls_back_to_text_and_deduplicates(env, monkeypatch):
    attempts = []

    def send(message, channel, blocks=None):
        attempts.append((message, blocks))
        return blocks is None

    monkeypatch.setattr(NotificationService, 'send_slack', staticmethod(send))
    env['strategy'].scan()
    env['strategy'].scan()
    assert len(attempts) == 2
    assert attempts[0][0] == attempts[1][0]
    assert attempts[0][1][1]['type'] == 'table'
    assert attempts[1][1] is None
    assert env['strategy']._summary_slot == '2026-11-22 09'
