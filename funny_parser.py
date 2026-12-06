"""LL(1) парсер Funny (рекурсивный спуск) + режим паники."""
from lexer import tokenize
from nodes import Node


class ParseError(Exception):
    def __init__(self, tok, msg):
        super().__init__(msg)
        self.tok, self.msg = tok, msg


REL = {"==", "!=", "<", "<=", ">", ">="}
SYNC_KW = {"if", "while", "assert", "assume", "var"}  # на них паника останавливается


def describe(tok):
    return "конец файла" if tok.kind == "EOF" else f"'{tok.text}'"


class Parser:
    def __init__(self, tokens, errors):
        self.t, self.i, self.errors = tokens, 0, errors

    # ---------- утилиты ----------
    def peek(self):
        return self.t[self.i]

    def next(self):
        tok = self.t[self.i]
        if tok.kind != "EOF":
            self.i += 1
        return tok

    def expect(self, kind, what):
        tok = self.peek()
        if tok.kind != kind:
            raise ParseError(tok, f"ожидалось {what}, найдено {describe(tok)}")
        return self.next()

    def report(self, e):
        self.errors.append((e.tok.line, e.tok.col, e.msg))

    # ---------- восстановление после ошибок (режим паники) ----------
    def sync_stmt(self, start):
        """Пропустить токены до ';' (включительно), '}' или ключевого слова оператора."""
        if self.i == start and self.peek().kind not in ("EOF", "}"):
            self.next()  # гарантия прогресса -> нет зацикливания
        while self.peek().kind not in ("EOF", "}"):
            k = self.peek().kind
            if k == ";":
                self.next()
                return
            if k in SYNC_KW:
                return
            self.next()

    def sync_top(self, start):
        """Пропустить до конца ближайшего блока { ... } верхнего уровня."""
        if self.i == start:
            self.next()
        depth = 0
        while self.peek().kind != "EOF":
            k = self.next().kind
            if k == "{":
                depth += 1
            elif k == "}":
                depth -= 1
                if depth <= 0:
                    return

    # ---------- программа и функции ----------
    def program(self):
        first = self.peek()
        if first.kind == "EOF":
            self.errors.append((1, 1, "пустая программа: ожидалась хотя бы одна функция"))
            return Node("Program", first, functions=[])
        funcs = []
        while self.peek().kind != "EOF":
            start = self.i
            try:
                funcs.append(self.function())
            except ParseError as e:
                self.report(e)
                self.sync_top(start)
        return Node("Program", first, functions=funcs)

    def function(self):
        name = self.expect("ID", "имя функции")
        self.expect("(", "'('")
        params = [] if self.peek().kind == ")" else self.params()
        self.expect(")", "')'")
        self.expect("returns", "'returns'")
        if self.peek().kind == "(":
            self.next()
            rets = self.params()
            self.expect(")", "')'")
        else:
            rets = [self.param()]
        req = ens = None
        if self.peek().kind == "requires":
            self.next()
            req = self.expr()
        if self.peek().kind == "ensures":
            self.next()
            ens = self.expr()
        body = self.block()
        return Node("Function", name, name=name.text, params=params,
                    returns=rets, requires=req, ensures=ens, body=body)

    def params(self):
        res = [self.param()]
        while self.peek().kind == ",":
            self.next()
            res.append(self.param())
        return res

    def param(self):
        name = self.expect("ID", "имя параметра")
        self.expect(":", "':'")
        return Node("Param", name, name=name.text, type=self.type())

    def type(self):
        t = self.peek()
        if t.kind not in ("int", "bool"):
            raise ParseError(t, f"ожидался тип (int или bool), найдено {describe(t)}")
        self.next()
        ty = t.text
        while self.peek().kind == "[":
            self.next()
            self.expect("]", "']'")
            ty += "[]"
        return ty

    # ---------- операторы ----------
    def block(self):
        lb = self.expect("{", "'{'")
        stmts = []
        while self.peek().kind not in ("}", "EOF"):
            start = self.i
            try:
                stmts.append(self.stmt())
            except ParseError as e:
                self.report(e)
                self.sync_stmt(start)
        if self.peek().kind == "EOF":
            raise ParseError(self.peek(),
                             f"не закрыт блок '{{' (открыт в {lb.line}:{lb.col}), найден конец файла")
        self.next()  # '}'
        return Node("Block", lb, body=stmts)

    def stmt(self):
        t = self.peek()
        k = t.kind
        if k == "{":
            return self.block()
        if k == "if":
            self.next()
            self.expect("(", "'(' после if")
            c = self.expr()
            self.expect(")", "')'")
            th = self.stmt()
            el = None
            if self.peek().kind == "else":  # else привязывается к ближайшему if
                self.next()
                el = self.stmt()
            return Node("If", t, cond=c, then=th, orelse=el)
        if k == "while":
            self.next()
            self.expect("(", "'(' после while")
            c = self.expr()
            self.expect(")", "')'")
            return Node("While", t, cond=c, body=self.stmt())
        if k in ("assert", "assume"):
            self.next()
            e = self.expr()
            self.expect(";", "';'")
            return Node("Assert" if k == "assert" else "Assume", t, cond=e)
        if k == "var":
            self.next()
            name = self.expect("ID", "имя переменной")
            self.expect(":", "':'")
            ty = self.type()
            init = None
            if self.peek().kind == "=":
                self.next()
                init = self.expr()
            self.expect(";", "';'")
            return Node("VarDecl", t, name=name.text, type=ty, init=init)
        if k == "ID":
            return self.assign()
        raise ParseError(t, f"ожидался оператор, найдено {describe(t)}")

    def assign(self):
        name = self.next()
        idxs = []
        while self.peek().kind == "[":
            self.next()
            idxs.append(self.expr())
            self.expect("]", "']'")
        eq = self.expect("=", "'=' (присваивание)")
        value = self.expr()
        self.expect(";", "';'")
        # a[i] = v  ==>  a = store(a, i, v)   (функциональное обновление массива)
        return Node("Assign", eq, target=name.text,
                    value=self.desugar(Node("Var", name, name=name.text), idxs, value, eq))

    def desugar(self, base, idxs, value, tok):
        if not idxs:
            return value
        i = idxs[0]
        inner = self.desugar(Node("Index", tok, array=base, index=i), idxs[1:], value, tok)
        return Node("Store", tok, array=base, index=i, value=inner)

    # ---------- выражения (приоритеты: or < and < not < сравнения < +- < */% < унарный - < [] ) ----------
    def binary(self, sub, ops):
        left = sub()
        while self.peek().kind in ops:
            op = self.next()
            right = sub()
            left = Node("BinOp", op, op=op.kind, left=left, right=right)
        return left

    def expr(self):
        return self.binary(self.and_, ("or",))

    def and_(self):
        return self.binary(self.not_, ("and",))

    def not_(self):
        if self.peek().kind == "not":
            t = self.next()
            return Node("UnOp", t, op="not", operand=self.not_())
        return self.cmp_()

    def cmp_(self):  # неассоциативно: a < b < c -- ошибка
        left = self.add()
        if self.peek().kind in REL:
            op = self.next()
            left = Node("BinOp", op, op=op.kind, left=left, right=self.add())
        return left

    def add(self):
        return self.binary(self.mul, ("+", "-"))

    def mul(self):
        return self.binary(self.unary, ("*", "/", "%"))

    def unary(self):
        if self.peek().kind == "-":
            t = self.next()
            return Node("UnOp", t, op="-", operand=self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while self.peek().kind == "[":
            t = self.next()
            i = self.expr()
            self.expect("]", "']'")
            e = Node("Index", t, array=e, index=i)
        return e

    def primary(self):
        t = self.peek()
        if t.kind == "NUM":
            self.next()
            return Node("Num", t, value=int(t.text))
        if t.kind in ("true", "false"):
            self.next()
            return Node("Bool", t, value=t.kind == "true")
        if t.kind == "ID":
            self.next()
            if self.peek().kind == "(":
                self.next()
                args = []
                if self.peek().kind != ")":
                    args.append(self.expr())
                    while self.peek().kind == ",":
                        self.next()
                        args.append(self.expr())
                self.expect(")", "')'")
                return Node("Call", t, name=t.text, args=args)
            return Node("Var", t, name=t.text)
        if t.kind == "(":
            self.next()
            e = self.expr()
            self.expect(")", "')'")
            return e
        raise ParseError(t, f"ожидалось выражение, найдено {describe(t)}")


def parse(src):
    """Возвращает (AST, список ошибок [(line, col, msg)])."""
    toks, errors = tokenize(src)
    p = Parser(toks, errors)
    try:
        ast = p.program()
    except RecursionError:
        errors.append((1, 1, "слишком глубокая вложенность"))
        ast = None
    seen, res = set(), []
    for e in sorted(errors):
        if e[:2] not in seen:  # одна ошибка на позицию
            seen.add(e[:2])
            res.append(e)
    return ast, res
