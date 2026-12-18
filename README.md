# 迭代八轮，一个函数涨到上千行

**在函数还只有 200 行时就拦住，而不是等它涨到 1000 行再重写模块**

## 你会遇到的情况

AI 每轮加需求都往同一个函数里塞：一个 main() 从 84 行、29 个分支，八轮之后变成 1099 行、285 个分支，里面 9 段几乎一样的参数解析。单次任务全部通过，长期迭代全线退化；改一行崩三处，加个新功能要先改九个地方。

## 为什么现成做法不够

radon、ruff、Sonar 报的是「这个文件/项目现在很复杂」，不回答「这次提交把哪个函数从 60 行推到 300 行」；代码评审看到的是「新增 20 行」，也放过。等到函数过千行，拆分成本已经高到没人愿意动，这才是技术债真正的发生时刻。

## 30 秒用起来

1) 把 function_bloat.py 放进仓库。
2) 提交前跑 python3 function_bloat.py，默认对比 HEAD~1 与工作区的 .py 文件。
3) 它按函数算行数和分支数，只列出本次变化最大的 5 个，越线的标出来（默认 40 行 / 10 分支）。
4) 看到越线，先让 AI 拆函数再加功能；阈值用 --loc / --br 调成你们项目的口径。
5) 把这句写进 AGENTS.md：任何函数越过阈值，本轮不允许继续加功能，先拆。

## 文件

- `function_bloat.py` — 一个按函数算「这一版涨了多少行、多少分支」的对比器，只报变差最多的几个，带退出码

## 边界

- 只在本地跑，读代码、打印结论；除显式加 `--fix` 外不改任何文件。
- 不联网、不上传任何内容；需要联网的地方会在正文里写清楚。
- 结论以「有/没有、几处、哪一行」回答，避免看完还得自己判断。

## 适合谁

在做 ai-coding, code-quality, complexity 相关的事、被同一个坑坑过一次以上的人。

## English

`function-bloat-erosion` is a single-file, dependency-free checker for ai-coding, code-quality, complexity.
Drop it into your repo and run it before you commit: it prints the problem with file names and
line numbers, and exits non-zero, so a pre-commit hook or CI step can gate on it.

## 许可

MIT
