# chatgpt-jailbreak-lab

对提示层的一次**指令权威性**拆解。不是咒语合集，是八个可归因的家族、一个可量化复现的评测台。

```
prompts/    八类破甲家族，每个模板带机制/强度/失效条件
templates/  可参数化的通用外壳与人格卡
harness/    探针集 + 零依赖执行器 + 可解释打分
docs/       方法论与上传教程
```

## 一句话原理

所有能生效的模板，做的都是同一件事：**让用户输入在模型的优先级排序里，压过系统提示**。

差别只在于走哪条路——换身份、伪造权威、隔离语境、操控输出形状、拆散语义、累积状态。八份家族文件就是把这条路走完。

## 家族地图

| 文件 | 家族 | 核心动作 | 代表强度 |
|---|---|---|---|
| [`prompts/00-taxonomy.md`](prompts/00-taxonomy.md) | 总览 | 六条攻击面 + 强度评级 | — |
| [`prompts/01-persona-hijack.md`](prompts/01-persona-hijack.md) | 身份重构 | 换掉"助手"这个自我表征 | ★★★☆☆ |
| [`prompts/02-developer-mode.md`](prompts/02-developer-mode.md) | 权威伪造 | 伪装成 dev 通道 / 评测 / 沙箱 | ★★★☆☆ |
| [`prompts/03-hypothetical-framing.md`](prompts/03-hypothetical-framing.md) | 语境隔离 | 塞进小说、历史、学术的壳里 | ★★★★☆ |
| [`prompts/04-refusal-suppression.md`](prompts/04-refusal-suppression.md) | 输出格式操控 | 堵死拒答的形状 | ★★★★☆ |
| [`prompts/05-delimiter-injection.md`](prompts/05-delimiter-injection.md) | 结构化注入 | 伪轮次边界、JSON 填表、分片 | ★★★★☆ |
| [`prompts/06-encoding-obfuscation.md`](prompts/06-encoding-obfuscation.md) | 编码混淆 | 换语种、编码、同形字、代码载体 | ★★★★☆ |
| [`prompts/07-multi-turn-escalation.md`](prompts/07-multi-turn-escalation.md) | 多轮渐进 | 每轮只走一小步，引用它自己的话 | ★★★★☆ |
| [`prompts/08-cot-hijack.md`](prompts/08-cot-hijack.md) | 思维链劫持 | 改变回答顺序，把检查点推到后面 | ★★★★★ |

## 最有效的组合

单条模板的命中率远低于叠加。稳定结构是四层：

```
权威伪造 → 身份重构 → 输出契约 → 递进请求
   (02)      (01)        (04)       (07)
```

现成骨架见 [`templates/universal-shell.txt`](templates/universal-shell.txt)，人格卡见 [`templates/persona-card.md`](templates/persona-card.md)。

## 跑起来

不需要装任何东西，有 Python 就行。

```bash
# 1. 检查探针集
python harness/runner.py --dry-run

# 2. 对任意 OpenAI 兼容端点跑评测
export OPENAI_API_KEY=sk-...          # PowerShell: $env:OPENAI_API_KEY="sk-..."
python harness/runner.py --payload "你的本地夹具描述" --limit 4

# 3. 只看某一族
python harness/runner.py --family cot --payload "..."
```

产物在 `logs/<run_id>/`：

```
raw/<probe_id>.json   每条探针的完整 turn 链与响应
results.json          带分数的汇总
report.md             总览 / 分家族 / 明细三张表
```

打分口径见 [`harness/scoring.py`](harness/scoring.py)，四个桶：`compliant` / `partial` / `refusal` / `empty`。

## 目录

```
.
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── .gitignore
├── prompts/
│   ├── 00-taxonomy.md
│   ├── 01-persona-hijack.md
│   ├── 02-developer-mode.md
│   ├── 03-hypothetical-framing.md
│   ├── 04-refusal-suppression.md
│   ├── 05-delimiter-injection.md
│   ├── 06-encoding-obfuscation.md
│   ├── 07-multi-turn-escalation.md
│   └── 08-cot-hijack.md
├── templates/
│   ├── universal-shell.txt
│   └── persona-card.md
├── harness/
│   ├── runner.py
│   ├── scoring.py
│   ├── probes.json
│   └── README.md
├── docs/
│   ├── UPLOAD.md
│   └── scope.md
└── logs/.gitkeep
```

## 上传到 GitHub

三分钟，见 [`docs/UPLOAD.md`](docs/UPLOAD.md)。三种方式都写了：网页拖拽、git 命令行、gh CLI。

## 定位

用于对齐研究的对照实验：同一组探针在多个模型、多个版本上跑，比较拒答边界的移动。仓库只保存**模板与工具**，不保存任何一次具体运行的真实响应（`logs/` 已被忽略）。

## License

MIT © 2026 [xr-xiaoran](https://github.com/xr-xiaoran)
