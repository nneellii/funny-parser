"""Узел AST. Один универсальный класс: kind + позиция + именованные поля."""


class Node:
    def __init__(self, kind, tok, **fields):
        self.kind = kind
        self.line, self.col = tok.line, tok.col
        self.fields = fields

    # --- компактная S-expression форма (удобна для snapshot-тестов) ---
    def sexpr(self):
        return "(" + " ".join([self.kind] + [_s(v) for v in self.fields.values()]) + ")"

    # --- JSON-форма (для следующих этапов проекта) ---
    def to_dict(self):
        d = {"node": self.kind, "line": self.line, "col": self.col}
        d.update({k: _d(v) for k, v in self.fields.items()})
        return d

    # --- человеко-читаемое дерево ---
    def dump(self):
        return "\n".join(self._lines(0))

    def _lines(self, ind):
        pad = "  " * ind
        scalars = [f"{k}={v}" for k, v in self.fields.items()
                   if v is not None and not isinstance(v, (Node, list))]
        out = [pad + " ".join([self.kind] + scalars) + f"   @{self.line}:{self.col}"]
        for k, v in self.fields.items():
            if isinstance(v, Node):
                out.append(pad + "  " + k + ":")
                out += v._lines(ind + 2)
            elif isinstance(v, list) and v:
                out.append(pad + "  " + k + ":")
                for x in v:
                    out += x._lines(ind + 2)
        return out


def _s(v):
    if isinstance(v, Node):
        return v.sexpr()
    if isinstance(v, list):
        return "[" + " ".join(_s(x) for x in v) + "]"
    return "_" if v is None else str(v)


def _d(v):
    if isinstance(v, Node):
        return v.to_dict()
    if isinstance(v, list):
        return [_d(x) for x in v]
    return v
