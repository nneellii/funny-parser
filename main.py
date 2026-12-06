"""CLI: python main.py [файл] [--json]   (без файла читает stdin)"""
import argparse
import json
import sys

from funny_parser import parse


def main():
    ap = argparse.ArgumentParser(description="Парсер Funny -> AST")
    ap.add_argument("file", nargs="?", help="файл с программой (иначе stdin)")
    ap.add_argument("--json", action="store_true", help="вывести AST в JSON")
    a = ap.parse_args()

    src = open(a.file, encoding="utf-8").read() if a.file else sys.stdin.read()
    name = a.file or "<stdin>"
    ast, errs = parse(src)
    for line, col, msg in errs:
        print(f"{name}:{line}:{col}: ошибка: {msg}", file=sys.stderr)
    if errs:
        return 1
    print(json.dumps(ast.to_dict(), ensure_ascii=False, indent=2) if a.json else ast.dump())
    return 0


if __name__ == "__main__":
    sys.exit(main())
