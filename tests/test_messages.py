"""Every Czech text the server can send has an English one."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.messages import tr  # noqa: E402

CZECH = re.compile('[áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ]')


def texts():
    """String constants (f-strings with a sample in place of the values) in errors and in the audit log."""
    def text(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.JoinedStr):
            return ''.join(v.value if isinstance(v, ast.Constant) else 'X' for v in n.values)

    def walk(n):
        t = text(n)
        if t is not None:
            yield t
            return
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):   # 'text: ' + value
            parts = [text(n.left), text(n.right)]
            if any(parts):
                yield ''.join('X' if p is None else p for p in parts)
                return
        for child in ast.iter_child_nodes(n):
            yield from walk(child)
    tree = ast.parse((ROOT / 'app' / 'main.py').read_text(encoding='utf-8'))
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and ast.unparse(n.func) in ('HTTPException', 'ValueError', '_ntf_audit', '_validity_value', '_scale'):
            for a in n.args:
                yield from walk(a)


def test_all_translated():
    missing = sorted({t for t in texts() if CZECH.search(t) and CZECH.search(tr(t))})
    assert not missing, missing


def test_values_and_nesting():
    assert tr('Od: neplatný čas') == 'From: invalid time' and tr('Chybné přihlášení', 'cs') == 'Chybné přihlášení'
    assert tr('Neplatný vzhled oznámení – bg: barva ve tvaru #RRGGBB') == 'Invalid look of notifications – bg: a colour like #RRGGBB'
    assert tr('anything else') == 'anything else' and tr(None) is None
