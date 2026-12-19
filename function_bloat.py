#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""function_bloat.py — 这一版改动，把哪个函数撑胖了。

现场：AI 每轮加需求都往同一个函数里堆，从 84 行涨到 1099 行、分支从 29 涨到 285，
里面 9 段几乎一样的参数解析。改一行崩三处，但代码评审只看见"新增了 20 行"。

用法：
    python3 function_bloat.py                  # 工作区 vs HEAD~1
    python3 function_bloat.py --base origin/main
    python3 function_bloat.py --file src/app.py
    python3 function_bloat.py --top 10 --loc 60 --br 15
    python3 function_bloat.py --all            # 连本次没动过的函数也一起判
退出码：0 无恶化，1 有函数本次越线，2 用法/环境问题。
"""
import argparse
import ast
import json
import os
import subprocess
import sys

BRANCH = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
          ast.BoolOp, ast.IfExp, ast.ExceptHandler, getattr(ast, "match_case", ast.Pass))
NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _walk_no_nested(node):
    """遍历函数体，但不进入嵌套函数/类：嵌套的复杂度算它自己的，不重复记到外层。"""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, NESTED):
            stack.extend(ast.iter_child_nodes(n))


def branches(node):
    return sum(1 for n in _walk_no_nested(node) if isinstance(n, BRANCH))


def loc_of(node):
    """函数行数，扣掉直接嵌在里面的函数/类的行：嵌套的那几行算它自己的条目。"""
    total = (node.end_lineno or node.lineno) - node.lineno + 1
    for n in _walk_no_nested(node):
        if isinstance(n, NESTED):
            total -= (n.end_lineno or n.lineno) - n.lineno + 1
    return max(1, total)


def funcs(src):
    """列出所有函数，嵌套的定义按 Class.method / outer.inner 单独记一条。"""
    tree = ast.parse(src)
    out = {}

    def visit(node, path):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = ".".join(path + [child.name])
                out[name] = {"loc": loc_of(child), "br": branches(child),
                             "line": child.lineno}
                visit(child, path + [child.name])
            elif isinstance(child, ast.ClassDef):
                visit(child, path + [child.name])
            else:
                visit(child, path)

    visit(tree, [])
    return out


def show(rev, path):
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (rev, path)],
                           capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout if r.returncode == 0 else None


def changed_files(base):
    r = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", base, "--"],
                       capture_output=True, text=True)
    return [f for f in r.stdout.splitlines() if f.endswith(".py")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="HEAD~1", help="对比基线，默认 HEAD~1")
    ap.add_argument("--file", default=None, help="只检查这一个文件")
    ap.add_argument("--loc", type=int, default=40, help="单函数行数阈值，默认 40")
    ap.add_argument("--br", type=int, default=10, help="单函数分支阈值，默认 10")
    ap.add_argument("--top", type=int, default=5, help="最多打印几个，默认 5")
    ap.add_argument("--all", action="store_true", help="本次没改动的函数也参与判定")
    ap.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    a = ap.parse_args()

    if subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True).returncode != 0:
        print("这里不是 git 仓库，没法做版本对比。cd 到项目里再跑。", file=sys.stderr)
        return 2
    if subprocess.run(["git", "rev-parse", "--verify", a.base], capture_output=True).returncode != 0:
        print("%s 不存在（可能只有一次提交），改用 HEAD 作为对照。" % a.base, file=sys.stderr)
        a.base = "HEAD"

    if a.file:
        if not os.path.exists(a.file):
            print("找不到 %s（拼错了？被删了？）" % a.file, file=sys.stderr)
            return 2
        files = [a.file]
    else:
        files = changed_files(a.base)
    if not files:
        if a.json:
            print(json.dumps({"base": a.base, "files": [], "flagged": 0}, ensure_ascii=False))
        else:
            print("与 %s 相比没有改动的 Python 文件。" % a.base)
        return 0

    rows, flagged, skipped = [], [], []
    for f in files:
        old_raw = show(a.base, f)
        try:
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                new_raw = fh.read()
        except OSError as e:
            print("跳过 %s（读不了：%s）" % (f, e), file=sys.stderr)
            continue
        try:
            new = funcs(new_raw)
        except SyntaxError as e:
            skipped.append({"file": f, "reason": "syntax: %s" % e})
            if not a.json:
                print("跳过 %s（语法错误，先修：%s）" % (f, e), file=sys.stderr)
            continue
        try:
            old = funcs(old_raw) if old_raw else {}
        except SyntaxError:
            old = {}
        for name, v in new.items():
            prev = old.get(name, {"loc": 0, "br": 0, "line": None})
            d_loc, d_br = v["loc"] - prev["loc"], v["br"] - prev["br"]
            touched = name not in old or d_loc != 0 or d_br != 0
            if not touched and not a.all:
                continue                      # 本次没动过的历史大函数不算这次的账
            over = v["loc"] >= a.loc or v["br"] >= a.br
            row = {"file": f, "func": name, "loc": v["loc"], "br": v["br"],
                   "d_loc": d_loc, "d_br": d_br, "line": v["line"], "over": over,
                   "touched": touched}
            rows.append(row)
            if over and touched:
                flagged.append(row)

    rows.sort(key=lambda r: (max(0, r["d_loc"]) * 2 + max(0, r["d_br"]) * 3
                             - (max(0, -r["d_loc"]) * 2 + max(0, -r["d_br"]) * 3), r["d_loc"]),
              reverse=True)
    if a.json:
        print(json.dumps({"base": a.base, "files": files, "rows": rows[:a.top],
                          "flagged": len(flagged), "skipped": skipped}, ensure_ascii=False, indent=1))
        return 1 if flagged else 0

    print("对比 %s → 工作区，%d 个文件、%d 个函数有变化" % (a.base, len(files), len(rows)))
    for r in rows[:a.top]:
        tag = "  ← 越线" if r["over"] else ""
        print("  %-38s %-30s L%-5s %d行→%d行 (%+d)  分支 %d→%d (%+d)%s"
              % (r["file"], r["func"], r["line"], r["loc"] - r["d_loc"], r["loc"], r["d_loc"],
                 r["br"] - r["d_br"], r["br"], r["d_br"], tag))
    if flagged:
        print("\n%d 个函数本次越过阈值（%d 行 / %d 分支）。下一步不是继续加功能，"
              "是先把这几个函数按职责拆开，再让 AI 加新功能。" % (len(flagged), a.loc, a.br))
        return 1
    print("\n本次没有函数越线。继续。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
