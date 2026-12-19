# 迭代八轮，一个函数涨到上千行

**在函数还只有 200 行时就拦住，而不是等它涨到 1000 行再重写模块**

## 你会遇到的情况

AI 每轮加需求都往同一个函数里塞：一个 main() 从 84 行、29 个分支，八轮之后变成 1099 行、285 个分支，里面 9 段几乎一样的参数解析。单次任务全部通过，长期迭代全线退化；改一行崩三处，加个新功能要先改九个地方。

## 为什么现成做法不够

radon、ruff、Sonar 报的是「这个文件/项目现在很复杂」，不回答「这次提交把哪个函数从 60 行推到 300 行」；代码评审看到的是「新增 20 行」，也放过。等到函数过千行，拆分成本已经高到没人愿意动，这才是技术债真正的发生时刻。

## 30 秒用起来

1. 把 `function_bloat.py` 放到仓库根目录（或任意能 `python3` 调用到的地方）。
2. 提交前跑 `python3 function_bloat.py`，默认拿工作区和 `HEAD~1` 比，只扫改过的 `.py`。
3. 它按函数算行数和分支数，只列本次变化最大的 5 个，越线的标 `← 越线`（默认 40 行 / 10 分支）。
4. 看到越线，先让 AI 拆函数再加功能；阈值用 `--loc` / `--br` 调成你们项目的口径，`--top` 控制打印条数。
5. 把这句写进 `AGENTS.md`：任何函数越过阈值，本轮不允许继续加功能，先拆。

```
python3 function_bloat.py                      # 工作区 vs HEAD~1
python3 function_bloat.py --base origin/main   # 和远端主干比，适合 CI
python3 function_bloat.py --file src/app.py    # 只查一个文件
python3 function_bloat.py --loc 60 --br 15 --top 10
python3 function_bloat.py --json               # 机器读，给 CI 贴评论用
```

退出码：`0` 没有函数越线；`1` 有函数本次越线（可直接当 gate）；`2` 不是 git 仓库、文件找不到这类用不了的情况。

## 怎么读结论

```
对比 HEAD → 工作区，1 个文件、1 个函数有变化
  app.py    small    L29    2行→46行 (+44)  分支 0→16 (+16)  ← 越线
```

左边三列是文件、函数名（类方法写成 `Class.method`，嵌套函数写成 `outer.inner`）、起始行；后面是本次行数与分支数的变化。只报变化，不改代码，除非你自己把它接进 pre-commit。

## 常见问题

1. **我的函数本来就有 600 行，为什么没被报出来？** 默认只算「本次动过」的函数——历史大函数不是这一版的账，硬报只会让每次提交都红。想全量体检用 `--all`，或单独对文件跑 `--file`。
2. **只改了一行、加了注释，为什么说没变化？** 判定看行数和分支数有没有变，不看字符。加注释、改字符串不影响复杂度，就不报；这也是它不吵的原因。
3. **嵌套函数和类方法怎么算？** 各算各的：`outer.inner`、`Class.method` 单独一条，外层的行数和分支都扣掉嵌套部分，不会重复记账。
4. **CI 里接会不会挡住正常合并？** 会挡住「本次把函数推过线」的提交，这正是目的。想先观察一段，先只跑 `--json` 打印、不读退出码，或用 `--loc 80` 把线放宽。
5. **和 radon / ruff / Sonar 是什么关系？** 它们判「现在有多复杂」，本工具判「这一版让哪个函数变差了多少」。两者可以并存：CI 里 radon 管存量，这个管增量。
6. **支持 JS/TS/Go 吗？** 目前只解析 Python（`ast`）。非 Python 项目可以先拿它当思路参考，别硬套。
7. **一次提交改了几十个文件会不会很慢？** 纯本地 `ast` 解析，几十个文件通常一两秒；文件多就用 `--top` 少打印几行，用 `--json` 喂给 CI。
8. **退出码 1 会不会影响 pre-commit 的其他钩子？** 只影响它自己那一步，别的钩子照跑；想只提醒不拦，把 `python3 function_bloat.py || true` 写进脚本即可。

## 文件

- `function_bloat.py` — 单文件、零依赖，按函数对比「这一版涨了多少行、多少分支」，只报变差最多的几个，带退出码

## 边界

- 只在本地跑，读代码、打印结论，不改任何文件。
- 不联网、不上传任何内容。
- 结论以「有/没有、几处、哪一行」回答，避免看完还得自己判断。

## 适合谁

在做 ai-coding、code-quality、complexity 相关的事、被同一个坑坑过一次以上的人；尤其是让 AI 连续改同一个文件的团队。

## English

`function-bloat-erosion` is a single-file, dependency-free checker for AI-driven code growth.
Run it before you commit: it compares the working tree against `HEAD~1` per function (not per file),
prints the biggest line/branch growth with file names and line numbers, flags functions that cross
your thresholds (default 40 lines / 10 branches), and exits non-zero so a pre-commit hook or CI step
can gate on it. Only functions touched by this commit are charged; use `--all` for a full audit,
`--json` for machine-readable output, `--base` to compare against a remote branch.

## 许可

MIT
