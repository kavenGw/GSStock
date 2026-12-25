"""清理 docs/stock-analytics/themes/ 下超过 THEME_DELETE_DAYS 天的主题档，并拆除全部入链。

- 年龄按 frontmatter `date` 算，与修改时间无关
- 未消化结论（theme date > 个股档 conviction_date）转成纯文本留在个股档，其余引用条目直接摘除
- 主题档自身或任一引用方有未提交改动时跳过该档，留给下次

用法：
    python scripts/prune_themes.py                      # 只预览
    python scripts/prune_themes.py --apply              # 落盘，改动路径写入 PATHS_FILE 供 git add
"""
from __future__ import annotations
import argparse
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts._docs_schema import THEME_DELETE_DAYS, _as_str_date, parse_frontmatter, theme_age_days
from scripts.lint_docs_refs import _BLOCK_RE, _render_block

KEEP_HEADING = '## 未消化事件（原主题档已清理）'
PATHS_FILE = Path('.omc/artifacts/prune_themes_paths.txt')

_FM_RE = re.compile(r'\A(---[^\n]*\n)(.*?\n)(---[^\n]*\n)', re.DOTALL)
_REFS_RE = re.compile(r'^related_docs:[^\n]*\n((?:[ \t]+[^\n]*\n|-[ \t][^\n]*\n|[ \t]*\n)*)', re.MULTILINE)
_LINK_RE = re.compile(r'\[([^\[\]\n]*)\]\((<[^>\n]*>|[^()\n]*(?:\([^()\n]*\)[^()\n]*)*)\)')


def _read(path: Path) -> tuple[str, str]:
    raw = path.read_bytes().decode('utf-8')
    return raw.replace('\r\n', '\n'), '\r\n' if '\r\n' in raw else '\n'


def _split_items(block: str) -> list[str]:
    m = re.search(r'^([ \t]*)- ', block, re.MULTILINE)
    if not m:
        return []
    return [s for s in re.split(rf'^(?={re.escape(m.group(1))}- )', block, flags=re.MULTILINE) if s.strip()]


def drop_refs(text: str, path: Path, targets: set[Path]) -> tuple[str, list[dict]]:
    """摘除 frontmatter related_docs 里指向 targets 的条目，其余文本逐字节保留。"""
    fm_m = _FM_RE.match(text)
    if not fm_m:
        return text, []
    refs_m = _REFS_RE.search(fm_m.group(2))
    if not refs_m:
        return text, []
    kept, dropped = [], []
    for chunk in _split_items(refs_m.group(1)):
        item = yaml.safe_load(chunk)[0]
        rel = item.get('path') if isinstance(item, dict) else None
        if rel and (path.parent / rel).resolve() in targets:
            dropped.append(item)
        else:
            kept.append(chunk)
    if not dropped:
        return text, []
    fm = fm_m.group(2)
    if kept:
        fm = fm[:refs_m.start(1)] + ''.join(kept) + fm[refs_m.end(1):]
    else:
        fm = fm[:refs_m.start()] + fm[refs_m.end():]
    return fm_m.group(1) + fm + fm_m.group(3) + text[fm_m.end():], dropped


def unlink_mentions(text: str, stems: set[str]) -> str:
    """行内链接去链留字；裸路径只留档名。"""
    def repl(m: re.Match) -> str:
        target = unquote(m.group(2).strip('<>').split('#')[0])
        return m.group(1) if Path(target).stem in stems and target.endswith('.md') else m.group(0)

    text = _LINK_RE.sub(repl, text)
    for stem in stems:
        if stem in text:
            text = re.sub(rf'(?:[\w.\-]+/)*{re.escape(stem)}\.md', lambda _: stem, text)
    return text


def _keep_line(theme: dict, stem: str, ref: dict) -> str:
    tag = '·'.join(str(ref[k]) for k in ('impact', 'magnitude') if ref.get(k))
    note = ' '.join(str(ref.get('note') or '').split())
    return (f"- {_as_str_date(theme['date'])} {theme.get('theme_name') or stem}"
            f"{f'【{tag}】' if tag else ''}{f'：{note}' if note else ''}")


def append_keep(text: str, lines: list[str]) -> str:
    if KEEP_HEADING in text:
        head, tail = text.split(KEEP_HEADING, 1)
        return head + KEEP_HEADING + '\n\n' + '\n'.join(lines) + '\n' + tail.lstrip('\n')
    return text.rstrip('\n') + f'\n\n{KEEP_HEADING}\n\n' + '\n'.join(lines) + '\n'


def _conviction(path: Path, fm: dict) -> str:
    if fm.get('doc_type') in ('buffett-events', 'buffett-related'):
        index = path.parent / 'index.md'
        fm = parse_frontmatter(index)[0] if index.exists() else {}
    return _as_str_date(fm.get('conviction_date'))


def _dirty(root: Path) -> set[Path]:
    def git(*args: str) -> str:
        return subprocess.run(['git', *args], cwd=root, capture_output=True, text=True,
                              encoding='utf-8', check=True).stdout
    top = Path(git('rev-parse', '--show-toplevel').strip())
    entries = git('status', '--porcelain', '-z', '-uall', '--no-renames').split('\0')
    return {(top / e[3:]).resolve() for e in entries if e}


def plan(root: Path, today: date, dirty: set[Path]) -> tuple[dict[Path, dict], dict[Path, str], list[str]]:
    """返回 (待删主题档, {改写文件: 新内容}, 跳过说明)。"""
    root = root.resolve()
    themes: dict[Path, dict] = {}
    skipped: list[str] = []
    for p in sorted((root / 'themes').glob('*.md')):
        fm, _ = parse_frontmatter(p)
        age = theme_age_days(fm, today)
        if age is None:
            if p.name != 'README.md':
                skipped.append(f'{p.name}: frontmatter 无有效 date')
        elif age > THEME_DELETE_DAYS:
            themes[p] = fm

    files = [p for ext in ('*.md', '*.yaml') for p in root.rglob(ext)]
    texts = {p: _read(p) for p in files}
    for p in list(themes):
        busy = [f for f in dirty if f in texts and (f == p or p.stem in unquote(texts[f][0]))]
        if busy:
            skipped.append(f'{p.name}: 未提交改动 {busy[0].name}')
            del themes[p]

    targets, stems = set(themes), {p.stem for p in themes}
    edits: dict[Path, str] = {}
    keeps: dict[Path, list[str]] = {}
    for p, (text, _) in texts.items():
        if p in targets or not stems:
            continue
        new, dropped = drop_refs(text, p, targets) if p.suffix == '.md' else (text, [])
        if dropped:
            fm, _ = parse_frontmatter(p)
            conviction = _conviction(p, fm)
            for ref in dropped:
                theme_path = (p.parent / ref['path']).resolve()
                theme = themes[theme_path]
                if conviction and _as_str_date(theme['date']) > conviction:
                    events = p.parent / 'events.md'
                    dest = events if fm.get('doc_type') == 'buffett-related' and events in texts else p
                    keeps.setdefault(dest, []).append(_keep_line(theme, theme_path.stem, ref))
            new_fm = yaml.safe_load(_FM_RE.match(new).group(2)) or {}
            new = _BLOCK_RE.sub(lambda _: _render_block(new_fm, p), new, count=1)
        if new != text:
            edits[p] = new
    for p, lines in keeps.items():
        edits[p] = append_keep(edits.get(p, texts[p][0]), sorted(set(lines)))
    for p, (text, _) in texts.items():
        if p in targets:
            continue
        cur = edits.get(p, text)
        new = unlink_mentions(cur, stems)
        if new != text:
            edits[p] = new
    return themes, edits, skipped


def apply(themes: dict[Path, dict], edits: dict[Path, str]) -> None:
    for p, text in edits.items():
        _, eol = _read(p)
        p.write_bytes(text.replace('\n', eol).encode('utf-8'))
    for p in themes:
        p.unlink()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='docs/stock-analytics')
    ap.add_argument('--apply', action='store_true', help='落盘（默认只预览）')
    args = ap.parse_args()

    root = Path(args.root)
    themes, edits, skipped = plan(root, date.today(), _dirty(root))
    for s in skipped:
        print(f'SKIP {s}')
    if not themes:
        print('无过期主题档')
        return 0
    for p in themes:
        print(f'DEL  {p.name}')
    print(f"{'已' if args.apply else '将'}清理 {len(themes)} 份主题档，改写 {len(edits)} 份引用方")
    if args.apply:
        apply(themes, edits)
        PATHS_FILE.parent.mkdir(parents=True, exist_ok=True)
        repo = Path.cwd().resolve()
        PATHS_FILE.write_text(
            ''.join(f'{p.relative_to(repo).as_posix()}\n' for p in [*themes, *edits]),
            encoding='utf-8', newline='\n')
        print(f'改动路径：{PATHS_FILE.as_posix()}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
