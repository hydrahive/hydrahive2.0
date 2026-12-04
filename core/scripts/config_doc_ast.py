"""Statisches Inventar; der gescannte Code wird niemals importiert."""

from __future__ import annotations

import ast
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

PACKAGE = Path("core/src/hydrahive")
EDITABLE = PACKAGE / "settings/editable.py"
SHELL = PACKAGE / "tools/shell.py"
WRAPPERS = {
    PACKAGE / "settings/_archive.py": "_number",
    PACKAGE / "settings/_mail.py": "_flag",
    PACKAGE / "settings/_services.py": "_limit_seconds",
    PACKAGE / "projects/preview_port.py": "_env_port",
}
ENV_NAME = re.compile(r"HH_[A-Z0-9_]+\Z")
GUI_KEY = re.compile(r"[a-z][a-z0-9_]*\Z")
SECRET_NAME = re.compile(r"KEY|SECRET|TOKEN|PASSWORD|CREDENTIAL|DSN|DATABASE_URL")


@dataclass(frozen=True)
class Access:
    name: str
    path: Path
    line: int
    default: str | None = None
    gui_key: str | None = None
    secret: bool = False


def _string(node: ast.AST | None) -> str:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def _default(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and type(node.value) in (str, bool, int, float, type(None)):
        return repr(node.value)
    if (isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub))
            and isinstance(node.operand, ast.Constant) and type(node.operand.value) in (int, float)):
        return repr(ast.literal_eval(node))
    return None


def _arg(call: ast.Call, pos: int, name: str) -> ast.expr | None:
    if pos < len(call.args):
        return call.args[pos]
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _target(node: ast.expr, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_target(node.value, aliases)}.{node.attr}"
    return ""


def _aliases(tree: ast.Module) -> dict[str, str]:
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                aliases[item.asname or item.name.split(".")[0]] = (
                    item.name if item.asname else item.name.split(".")[0]
                )
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for item in node.names:
                aliases[item.asname or item.name] = f"{node.module}.{item.name}"
    return aliases


def _access(name, path, node, default=None, gui_key=None, secret=False):
    if ENV_NAME.fullmatch(name):
        secret = secret or bool(SECRET_NAME.search(name))
        return Access(name, path, node.lineno, None if secret else _default(default), gui_key, secret)
    return None


def _call_access(node: ast.Call, target: str, path: Path) -> Access | None:
    if target in {"os.getenv", "os.environ.get", "os.environ.setdefault", "os.environ.pop"}:
        return _access(_string(_arg(node, 0, "key")), path, node, _arg(node, 1, "default"))
    if target == "hydrahive.settings.overrides.env_or_override":
        return _access(_string(_arg(node, 1, "env_var")), path, node, _arg(node, 2, "default"))
    if target == WRAPPERS.get(path):
        # Die lokalen Wrapper reichen ihre ersten beiden Argumente an os.environ.get weiter.
        key = _arg(node, 0, "env" if target in {"_number", "_limit_seconds"} else "name")
        return _access(_string(key), path, node, _arg(node, 1, "default"))
    return None


def _registered(node: ast.AST, path: Path):
    """Die Registratur wird über overrides.resolve dynamisch gelesen."""
    if isinstance(node, ast.Assign):
        targets, value = node.targets, node.value
    elif isinstance(node, ast.AnnAssign):
        targets, value = [node.target], node.value
    else:
        return
    names = {t.id for t in targets if isinstance(t, ast.Name)}
    if path == EDITABLE and "EDITABLE_SETTINGS" in names and isinstance(value, (ast.List, ast.Tuple)):
        for entry in value.elts:
            if not isinstance(entry, ast.Call) or _target(entry.func, {}) != "EditableSetting":
                continue
            key = _string(_arg(entry, 0, "key"))
            if GUI_KEY.fullmatch(key):
                yield _access(_string(_arg(entry, 1, "env_var")), path, entry,
                              _arg(entry, 5, "default"), key, _string(_arg(entry, 2, "type")) == "secret")
    if path == SHELL and "_STATIC_ENV_DENYLIST" in names and isinstance(value, (ast.Set, ast.Tuple, ast.List)):
        # credentials.secret_sources liest die hier registrierten Namen dynamisch zur Schwärzung.
        for entry in value.elts:
            yield _access(_string(entry), path, entry, secret=True)


def scan_file(path: Path, root: Path):
    rel = path.relative_to(root)
    try:
        with tokenize.open(path) as source:
            tree = ast.parse(source.read(), filename=str(rel))
    except (SyntaxError, UnicodeError) as exc:
        # SyntaxError würde sonst die Zeile (möglicherweise mit Geheimnis) ausgeben.
        raise ValueError(f"Python-Quelle nicht lesbar: {rel}:{getattr(exc, 'lineno', '?')}") from None
    aliases = _aliases(tree)
    for node in ast.walk(tree):
        row = None
        if isinstance(node, ast.Call):
            row = _call_access(node, _target(node.func, aliases), rel)
        elif isinstance(node, ast.Subscript) and _target(node.value, aliases) == "os.environ":
            row = _access(_string(node.slice), rel, node)
        elif isinstance(node, ast.Compare):
            for left, op, right in zip([node.left, *node.comparators], node.ops, node.comparators):
                if isinstance(op, (ast.In, ast.NotIn)) and _target(right, aliases) == "os.environ":
                    row = _access(_string(left), rel, node)
        if row:
            yield row
        yield from (row for row in _registered(node, rel) if row)
