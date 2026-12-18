#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""function_bloat.py — 这一版改动，把哪个函数撑胖了。

现场：AI 每轮加需求都往同一个函数里堆，从 84 行涨到 1099 行、分支从 29 涨到 285，
里面 9 段几乎一样的参数解析。改一行崩三处，但代码评审只看见"新增了 20 行"。

用法：
    python3 scripts/function_bloat.py                     # 比 HEAD 与 HEAD~1 的 Python 文件
    python3 scripts/function_bloat.py --base origin/main
    python3 scripts/function_bloat.py --file src/app.py --base HEAD~3
阈值：单函数 ≥40 行、分支 ≥10 会被标出来；本次变差最多的 5 个排最前。
退出码：0 无恶化，1 有函数越过阈值。
"""
import argparse
import ast
import subprocess
import sys

BRANCH = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
          ast.BoolOp, ast.IfExp, ast.ExceptHandler, getattr(ast, "match_case", ast.Pass))


def branches(node):
    return sum(1 for n in ast.walk(node) if isinstance(n, BRANCH))


def funcs(src):
    tree = ast.parse(src)
    out = {}
    stack = [(tree, [])]
    while stack:
        node, path = stack.pop()
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = ".".join(path + [child.name])
                out[name] = {
                    "loc": (child.end_lineno or child.lineno) - child.lineno + 1,
                    "br": branches(child),
                }
                stack.append((child, path + [child.name]))
            elif isinstance(child, ast.ClassDef):
                stack.append((child, path + [child.name]))
    return out


def show(rev, path):
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (rev, path)], capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout if r.returncode == 0 else None


def changed_files(base):
    r = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", base, "--"],
                       capture_output=True, text=True)
    return [f for f in r.stdout.splitlines() if f.endswith(".py")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="HEAD~1")
    ap.add_argument("--file", default=None)
    ap.add_argument("--loc", type=int, default=40)
    ap.add_argument("--br", type=int, default=10)
    a = ap.parse_args()
    if subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True).returncode != 0:
        print("这里不是 git 仓库，没法做版本对比。cd 到项目里再跑，或用 --file 配 --base。")
        return 0
    if subprocess.run(["git", "rev-parse", "--verify", a.base], capture_output=True).returncode != 0:
        print("%s 不存在（可能只有一次提交），改用 HEAD 作为对照。" % a.base)
        a.base = "HEAD"

    files = [a.file] if a.file else changed_files(a.base)
    if not files:
        print("与 %s 相比没有改动的 Python 文件。" % a.base)
        return 0
    rows, bad = [], 0
    for f in files:
        old_raw = show(a.base, f)
        new_raw = open(f, "r", encoding="utf-8", errors="replace").read() if f else ""
        try:
            new = funcs(new_raw)
        except SyntaxError as e:
            print("跳过 %s（语法错误，先修：%s）" % (f, e))
            continue
        try:
            old = funcs(old_raw) if old_raw else {}
        except SyntaxError:
            old = {}
        for name, v in new.items():
            prev = old.get(name, {"loc": 0, "br": 0})
            d_loc, d_br = v["loc"] - prev["loc"], v["br"] - prev["br"]
            if d_loc or d_br:
                rows.append((d_loc * max(1, d_br), f, name, prev, v, d_loc, d_br))
            if v["loc"] >= a.loc or v["br"] >= a.br:
                bad += 1
    rows.sort(reverse=True)
    print("对比 %s → 工作区，%d 个文件有函数变化" % (a.base, len(files)))
    for _, f, name, prev, v, d_loc, d_br in rows[:5]:
        flag = "  ← 越线" if v["loc"] >= a.loc or v["br"] >= a.br else ""
        print("  %-40s %-34s %d行→%d行 (%+d)  分支 %d→%d (%+d)%s"
              % (f, name, prev["loc"], v["loc"], d_loc, prev["br"], v["br"], d_br, flag))
    if bad:
        print("\n%d 个函数越过阈值（%d 行 / %d 分支）。下一步不是继续加功能，"
              "是先把这几个函数按职责拆开，再让 AI 加新功能。" % (bad, a.loc, a.br))
        return 1
    print("\n没有函数越线。继续。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
