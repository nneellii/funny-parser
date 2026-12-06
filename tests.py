"""Тесты: python tests.py"""
import random
import unittest
from pathlib import Path

from funny_parser import parse

HDR = "f(a: int[], n: int) returns r: int "


def ok(src):
    ast, errs = parse(src)
    assert not errs, errs
    return ast.sexpr()


def errors(src):
    return parse(src)[1]


class Positive(unittest.TestCase):
    def test_minimal(self):  # snapshot
        self.assertEqual(
            ok("f() returns r: int { r = 1; }"),
            "(Program [(Function f [] [(Param r int)] _ _ (Block [(Assign r (Num 1))]))])")

    def test_precedence_and_assoc(self):  # 1 + 2*3 - a  =>  ((1 + (2*3)) - a)
        s = ok("f(a: int) returns r: int { r = 1 + 2 * 3 - a; }")
        self.assertIn("(Assign r (BinOp - (BinOp + (Num 1) (BinOp * (Num 2) (Num 3))) (Var a)))", s)

    def test_logic_precedence(self):  # not a and b or c => ((not a) and b) or c
        s = ok("f(a: bool, b: bool, c: bool) returns r: bool { r = not a and b or c; }")
        self.assertIn("(BinOp or (BinOp and (UnOp not (Var a)) (Var b)) (Var c))", s)

    def test_array_update_is_store(self):  # a[i] = 5  =>  a = store(a, i, 5)
        s = ok(HDR + "{ a[0] = 5; r = a[0]; }")
        self.assertIn("(Assign a (Store (Var a) (Num 0) (Num 5)))", s)
        self.assertIn("(Assign r (Index (Var a) (Num 0)))", s)

    def test_2d_array_update(self):
        s = ok("f(m: int[][]) returns r: int { m[1][2] = 7; }")
        self.assertIn("(Assign m (Store (Var m) (Num 1) (Store (Index (Var m) (Num 1)) (Num 2) (Num 7))))", s)

    def test_dangling_else(self):  # else -> ближайший if
        s = ok("f(a: bool, b: bool) returns x: int { if (a) if (b) x = 1; else x = 2; }")
        self.assertIn("(If (Var a) (If (Var b) (Assign x (Num 1)) (Assign x (Num 2))) _)", s)

    def test_contracts_while_assert_assume(self):
        s = ok("f(n: int) returns (r: int, ok: bool) requires n > 0 ensures r >= 0 "
               "{ var i: int = 0; while (i < n) { assert i >= 0; assume true; i = i + 1; } }")
        for part in ("(Param ok bool)", "(While", "(Assert", "(Assume", "(VarDecl i int"):
            self.assertIn(part, s)

    def test_call_and_symbolic_ops(self):
        s = ok("f(x: int) returns r: int { r = g(x, 1) % 2; assert x > 0 && !(x == 3) || false; }")
        self.assertIn("(Call g [(Var x) (Num 1)])", s)

    def test_comments_and_two_functions(self):
        s = ok("// c\nf() returns r: int { r = 0; }\ng() returns r: int { r = 1; } // end")
        self.assertEqual(s.count("(Function"), 2)

    def test_json(self):
        d = parse("f() returns r: int { r = 1; }")[0].to_dict()
        self.assertEqual(d["node"], "Program")
        self.assertEqual(d["functions"][0]["name"], "f")
        self.assertEqual(d["functions"][0]["line"], 1)

    def test_example_file(self):
        ast, errs = parse((Path(__file__).parent / "example.fn").read_text(encoding="utf-8"))
        self.assertEqual(errs, [])


class Negative(unittest.TestCase):
    def check(self, src, line, col, text):
        errs = errors(src)
        self.assertTrue(errs, "ошибка не обнаружена")
        self.assertEqual(errs[0][:2], (line, col))
        self.assertIn(text, errs[0][2])

    def test_empty(self):
        self.check("", 1, 1, "пустая программа")
        self.check("  // только комментарий\n", 1, 1, "пустая программа")

    def test_unclosed_paren(self):
        self.check("f() returns r: int {\n r = (1 + 2;\n}", 2, 12, "ожидалось ')'")

    def test_unclosed_block(self):
        self.check("f() returns r: int { r = 1;", 1, 28, "не закрыт блок")

    def test_extra_tokens(self):
        self.check("f() returns r: int { r = 1; } }", 1, 31, "ожидалось имя функции")

    def test_bad_operator(self):
        self.check("f() returns r: int { r = 1 + * 2; }", 1, 30, "ожидалось выражение")

    def test_missing_semicolon(self):
        self.check("f() returns r: int { r = 1 }", 1, 28, "ожидалось ';'")

    def test_bad_char(self):
        self.check("f() returns r: int { r = 1 @ 2; }", 1, 28, "недопустимый символ")

    def test_missing_returns(self):
        self.check("f() { r = 1; }", 1, 5, "'returns'")

    def test_chained_comparison(self):
        self.check("f(a: int) returns r: bool { r = 1 < a < 3; }", 1, 39, "ожидалось ';'")

    def test_recovery_reports_several_errors(self):
        errs = errors("f() returns r: int {\n r = ;\n x = 1 + ;\n r = 2;\n}")
        self.assertEqual([e[0] for e in errs], [2, 3])

    def test_recovery_continues_to_next_function(self):
        errs = errors("f( returns r: int { r = 1; }\ng() returns r: int { r = ; }")
        self.assertEqual([e[0] for e in errs], [1, 2])


class NoHang(unittest.TestCase):
    def test_fuzz_terminates(self):
        vocab = ("f ( ) { } [ ] ; : , = + - * / < == and or not if else while assert "
                 "assume var returns requires ensures int bool x 1 @ true").split()
        rnd = random.Random(1)
        for _ in range(3000):
            src = " ".join(rnd.choice(vocab) for _ in range(rnd.randint(0, 25)))
            parse(src)  # главное - завершиться без исключений


if __name__ == "__main__":
    unittest.main()
