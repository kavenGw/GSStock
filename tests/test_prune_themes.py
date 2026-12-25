from datetime import date, timedelta
from pathlib import Path

from scripts._docs_schema import is_frozen_theme, parse_frontmatter
from scripts.lint_docs_refs import _check, _gather
from scripts.prune_themes import KEEP_HEADING, apply, plan, unlink_mentions

TODAY = date(2026, 12, 25)
OLD = '2026-09-13-旧主题涨180%'
MID = '2026-11-01-冻结主题'


def _w(p: Path, text: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return p


def _theme(root: Path, stem: str, refs: str = '') -> Path:
    return _w(root / 'themes' / f'{stem}.md',
              f"---\ndoc_type: theme\ntheme_name: 名-{stem[11:]}\nthemes: [x]\ndate: '{stem[:10]}'\n{refs}---\n# T\n")


def _flat(root: Path, conviction: str, refs: str, body: str = '') -> Path:
    return _w(root / 'sectors/s/ss/a.md',
              f'---\ndoc_type: buffett\nconviction_date: {conviction}\nrelated_docs:\n{refs}thesis: t\n---\n# A\n{body}')


def _ref(stem: str, extra: str = '') -> str:
    return f'- path: ../../../themes/{stem}.md\n  note: 结论甲\n    续行\n{extra}  symmetric: true\n'


def _run(root: Path, dirty=frozenset()):
    themes, edits, skipped = plan(root, TODAY, set(dirty))
    apply(themes, edits)
    return themes, skipped


def test_boundary_90_days(tmp_path):
    keep = _theme(tmp_path, f'{TODAY - timedelta(days=90)}-甲')
    gone = _theme(tmp_path, f'{TODAY - timedelta(days=91)}-乙')
    _run(tmp_path)
    assert keep.exists() and not gone.exists()


def test_undigested_kept_and_other_refs_untouched(tmp_path):
    _theme(tmp_path, OLD)
    _theme(tmp_path, MID)
    a = _flat(tmp_path, '2026-08-01', _ref(OLD, '  impact: 动摇\n  magnitude: 中\n') + _ref(MID))
    _run(tmp_path)
    fm, body = parse_frontmatter(a)
    assert [r['path'] for r in fm['related_docs']] == [f'../../../themes/{MID}.md']
    assert fm['thesis'] == 't'
    assert f'{KEEP_HEADING}\n\n- 2026-09-13 名-旧主题涨180%【动摇·中】：结论甲 续行\n' in body


def test_digested_dropped_and_empty_key_removed(tmp_path):
    _theme(tmp_path, OLD)
    a = _flat(tmp_path, '2026-10-01', _ref(OLD))
    _run(tmp_path)
    fm, body = parse_frontmatter(a)
    assert 'related_docs' not in fm and KEEP_HEADING not in body


def test_folder_doc_uses_index_conviction(tmp_path):
    _theme(tmp_path, OLD)
    d = tmp_path / 'sectors/s/ss/甲'
    _w(d / 'index.md', '---\ndoc_type: buffett\nconviction_date: 2026-08-01\n---\n# I\n')
    ev = _w(d / 'events.md', f'---\ndoc_type: buffett-events\nrelated_docs:\n  - path: ../../../../themes/{OLD}.md\n    note: n\n---\n# E\n')
    _run(tmp_path)
    assert KEEP_HEADING in ev.read_text(encoding='utf-8')


def test_dirty_referrer_skips_theme(tmp_path):
    t = _theme(tmp_path, OLD)
    a = _flat(tmp_path, '2026-08-01', _ref(OLD))
    before = a.read_bytes()
    _, skipped = _run(tmp_path, {a.resolve()})
    assert t.exists() and a.read_bytes() == before and skipped


def test_unlink_mentions():
    enc = OLD.replace('%', '%25')
    text = f'见[专题](../themes/{enc}.md#x)与 `themes/{OLD}.md`、[别的](b.md)'
    assert unlink_mentions(text, {OLD}) == f'见专题与 `{OLD}`、[别的](b.md)'


def test_frozen_theme_exempt_from_symmetry(tmp_path):
    today = date.today()
    refs = 'related_docs:\n- path: ../sectors/s/ss/a.md\n'
    _w(tmp_path / 'sectors/s/ss/a.md', '---\ndoc_type: buffett\n---\n# A\n')
    fresh = _theme(tmp_path, f'{today - timedelta(days=30)}-新', refs)
    assert not is_frozen_theme(parse_frontmatter(fresh)[0])
    assert len(_check(_gather(tmp_path))) == 1
    fresh.unlink()
    _theme(tmp_path, f'{today - timedelta(days=31)}-冻', refs)
    assert _check(_gather(tmp_path)) == []
