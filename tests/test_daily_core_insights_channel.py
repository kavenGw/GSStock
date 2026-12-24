import json

import pytest

from app.config.notification_config import CHANNEL_DAILY, CHANNEL_INSIGHT, CHANNEL_WATCH
from app.llm.router import llm_router
from app.services.briefing import BriefingService
from app.services.notification import NotificationService as N
from app.services.watch_analysis_service import WatchAnalysisService
from app.services.watch_service import WatchService


class FakeProvider:
    def __init__(self, payload):
        self.payload = payload

    def chat(self, messages, **kwargs):
        self.prompt = messages[-1]['content']
        return json.dumps(self.payload, ensure_ascii=False)


@pytest.fixture
def push(monkeypatch):
    monkeypatch.setattr(N, 'has_daily_push', lambda *a: False)
    monkeypatch.setattr(N, '_mark_daily_push', lambda *a: None)
    monkeypatch.setattr(N, 'format_briefing_summary', lambda: {'text': '📊 持仓概览'})
    for method in ('format_indices_summary', 'format_futures_summary',
                   'format_etf_premium_summary', 'format_adr_premium_summary',
                   'format_sectors_summary', 'format_dram_summary',
                   'format_technical_summary', 'format_calendar_events'):
        monkeypatch.setattr(N, method, lambda: '')
    monkeypatch.setattr(N, 'format_github_release_updates', lambda: ([], []))
    monkeypatch.setattr(N, 'build_market_blocks', lambda **kw: [])
    monkeypatch.setattr(N, 'format_watch_range_stats', lambda: [{'text': '区间统计', 'blocks': []}])
    monkeypatch.setattr(N, 'format_watch_analysis', lambda *a: {'text': '盯盘分析'})
    monkeypatch.setattr(WatchAnalysisService, 'analyze_stocks', lambda *a: None)
    monkeypatch.setattr(WatchService, 'get_all_today_analyses', lambda: [])
    monkeypatch.setattr(BriefingService, 'save_adr_premium_snapshot', lambda: None)

    def run(payload):
        sent = []

        def fake_send(text, channel, blocks=None):
            sent.append((channel, text, str(blocks)))
            return True

        monkeypatch.setattr(N, 'send_slack', fake_send)
        provider = FakeProvider(payload)
        monkeypatch.setattr(llm_router, 'route', lambda *a: provider)
        N.push_daily_report()
        run.prompt = provider.prompt
        return sent

    return run


def test_core_insights_prompt_excludes_positions(push):
    push({'core_insights': '市场分化', 'action_suggestions': ''})

    assert '持仓概览' not in push.prompt
    assert '持仓关注点' not in push.prompt


def test_core_insights_sent_once_to_insight_only(push):
    sent = push({'core_insights': '市场分化', 'action_suggestions': '保持谨慎'})

    hits = [m for m in sent if '市场分化' in m[1] or '市场分化' in m[2]]
    assert len(hits) == 1
    assert hits[0][0] == CHANNEL_INSIGHT
    assert '📅' in hits[0][1] and '保持谨慎' in hits[0][1]

    watch = [text for channel, text, _ in sent if channel == CHANNEL_WATCH]
    assert watch == ['区间统计', '盯盘分析']
    assert [text for channel, text, _ in sent if channel == CHANNEL_DAILY] == ['📊 持仓概览']


def test_no_insights_message_when_only_suggestions(push):
    sent = push({'core_insights': '', 'action_suggestions': '保持谨慎'})

    assert not any('保持谨慎' in text + blocks for _, text, blocks in sent)
    assert '📊 持仓概览' in [text for _, text, _ in sent]
