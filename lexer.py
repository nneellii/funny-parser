import re
from collections import namedtuple

Token = namedtuple("Token", "kind text line col")

KEYWORDS = {"returns", "requires", "ensures", "if", "else", "while",
            "assert", "assume", "var", "int", "bool", "true", "false",
            "and", "or", "not"}

ALIAS = {"&&": "and", "||": "or", "!": "not"}

TOKEN_RE = re.compile(r"""
    (?P<ws>[ \t\r]+)
  | (?P<nl>\n)
  | (?P<comment>//[^\n]*)
  | (?P<num>\d+)
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|<=|>=|&&|\|\||[-+*/%<>=!(){}\[\],;:])
  | (?P<bad>.)
""", re.X)


def tokenize(src):
    """Возвращает (токены, ошибки). Ошибка = (line, col, msg).
    Недопустимый символ пропускается, лексер продолжает работу."""
    toks, errs = [], []
    line, line_start = 1, 0
    for m in TOKEN_RE.finditer(src):
        kind, text = m.lastgroup, m.group()
        col = m.start() - line_start + 1
        if kind == "nl":
            line += 1
            line_start = m.end()
        elif kind in ("ws", "comment"):
            pass
        elif kind == "bad":
            errs.append((line, col, f"лексическая ошибка: недопустимый символ {text!r}"))
        elif kind == "num":
            toks.append(Token("NUM", text, line, col))
        elif kind == "id":
            toks.append(Token(text if text in KEYWORDS else "ID", text, line, col))
        else:
            toks.append(Token(ALIAS.get(text, text), text, line, col))
    toks.append(Token("EOF", "", line, len(src) - line_start + 1))
    return toks, errs
