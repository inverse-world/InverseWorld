# 评测指南

[返回首页](../README.zh-CN.md) · [Harness 配置](../native/README.zh-CN.md) · [English](evaluation.md)

先按[快速开始](../README.zh-CN.md#快速开始)安装依赖并生成合成示例。下列命令均在仓库根目录运行。示例可独立使用，无需正式题库的访问权限。

## 试跑一道题

将 [.env.example](../.env.example) 复制为 `.env`，填入服务商提供的接口地址、密钥和模型 ID。示例需要支持图片输入的模型。

```dotenv
INVERSEWORLD_BASE_URL=https://your-provider.example/v1
INVERSEWORLD_API_KEY=
INVERSEWORLD_MODEL=
```

旧版 `WOWBENCH_*` 配置仍然可用。新配置建议使用 `INVERSEWORLD_*` 前缀。

地址要包含服务商要求的版本路径，例如 `/v1`。程序会自动拼接 `/chat/completions`。系统环境变量优先于 `.env`。在交互式终端中，如果没有预先填写密钥，程序会提示你输入，输入内容不会显示。

```bash
python run.py --backend gateway --data data/demo --trials 1 --out runs/demo
```

这条命令会将示例题面和图片发给服务商，可能产生费用。作答保存在 `runs/demo/responses.jsonl`。未提供参考答案时，全部作答完成后，`summary.json` 中的状态会变为 `ready_for_scoring`，表示可以开始评分。

### 在本地为示例评分

**合成示例**使用单独的本地评分包，无需访问 HF。已有包含 `private/labels.jsonl` 的本地评分包也可通过 `--data` 指定。

```bash
python run.py --score runs/demo --data data/demo-scoring --rules-only
python collect.py runs/demo --out runs/main.csv
```

## 获取评测数据

程序默认读取 [CongminZ/InverseWorld](https://huggingface.co/datasets/CongminZ/InverseWorld)。首次正式评测时，如果 `data/evaluation/` 不存在或为空，程序会自动下载题面和素材。之后运行或断点续跑时，直接复用本地数据。

**访问权限**　数据集目前为私有，下载题目和评分文件都需要账号具备读取权限。执行一次 `hf auth login`，或者在环境变量或本地 `.env` 中填写 `HF_TOKEN`。它用于下载题库，调用模型仍使用服务商的 API Key。请妥善保管两种密钥。

如果想先准备数据、检查输入，执行以下命令即可。整个过程不会启动 Harness，也不会调用模型。

```bash
python run.py --download-only
python run.py --backend gateway --check
```

`--check` 始终离线运行。如果需要复现某个版本，用 `python run.py --download-only --hf-revision TAG_OR_COMMIT --data data/pinned` 将指定标签或提交对应的数据下载到空目录，再为评测命令加上 `--data data/pinned`。下载程序不会覆盖已有文件。

### 本地目录结构

也可以自行将评测输入放在 `data/evaluation/`，或用 `--data` 指定其他本地目录。指定的目录应直接包含以下内容。

```text
data/evaluation/
├── version.txt
├── questions.jsonl
└── media/
    └── ...
```

`version.txt` 记录数据版本，不能为空。`questions.jsonl` 用 UTF-8 编码，每行一道题。`question_id` 是唯一题号，`prompt` 是包含最终作答格式的英文题面，`media` 按作答所需的顺序列出素材的相对路径。下面是合成示例中的一行。

```json
{"question_id":"demo","prompt":"Which half of the image is blue? End with LEFT or RIGHT.","media":["media/example.png"]}
```

请用上述命令单独下载输入。完整克隆 HF 仓库会包含答案。将评分文件和往期结果置于智能体工作目录之外，评测时禁止检索原题和答案。本机命令行工具可能具备当前用户的文件访问权限，需要强制隔离时请使用独立环境。发送素材前请确认具有相应权限。

## 选择调用方式

下表用于说明如何选择调用方式。单独执行表中的命令会按默认设置连续跑三轮，单轮和分轮执行方式见[运行与续跑](#运行与续跑)。

| 调用方式 | 命令 | 使用的配置 |
| --- | --- | --- |
| 直接调用 Chat Completions | `python run.py --backend gateway --model MODEL_ID` | `INVERSEWORLD_BASE_URL` 和 `INVERSEWORLD_API_KEY` |
| 默认 Harness 接入官方 API | `python run.py --model kimi --official` | 对应厂商的 API Key |
| 默认 Harness 接入兼容网关 | `python run.py --model kimi` | 已配置的网关地址和密钥 |
| 用 Claude Code 运行所选模型 | `python run.py --model kimi --harness cc` | 与默认 Harness 的接口选择规则相同 |

运行 `python run.py --profiles` 查看内置模型配置，运行 `python run.py --help` 查看完整参数。程序识别出内置模型时，默认通过对应的命令行工具运行。如需直接调用 API，请明确指定 `--backend gateway`。

**直接调用 API** 时，程序将题面和有序素材作为一条用户消息发送。ZIP 中的图片和音频按压缩包内的顺序展开。视频默认以 `video_url` 发送。如果接口要求抽帧，`--video frames-audio --fps 1` 会每秒抽取一帧并附上第一条音轨，`--video frames` 则只发送画面。抽帧会改变模型看到的内容，程序会记录处理方式。直调模式接收文本回答，不执行本地工具，也不回收模型生成的文件。

**通过 Harness 调用 API** 时，命令行工具可以在一道题内多次调用模型，每次调用都可能计费。请参阅[中文版 Harness 配置说明](../native/README.zh-CN.md)，了解各厂商的密钥、模型 ID 和平台限制。`--check` 只检查本地输入，正式评测前请用少量题目确认服务商支持所需的模态、推理强度和工具。

## 运行与续跑

同一实验中请固定模型、Harness、输入和计划轮数。下列两条命令对应独立实验，执行时可能产生费用。

```bash
# 每题回答一次，完成后评分
python run.py --backend gateway --trials 1 --out runs/single

# 共跑三轮，每次开始或继续当前一轮
python run.py --backend gateway --one-round --out runs/repeated
```

- **轮次**　默认共评测 3 轮，每轮最多同时处理 3 道题。去掉 `--one-round` 会按顺序完成剩余各轮。如果整个实验只打算跑 1 轮，使用 `--trials 1`。
- **断点续跑**　每道题成功后立即保存。中断后在同一目录重复执行原命令，已完成的作答会自动跳过。当前轮还有缺失时，程序会在进入下一轮前暂停。可用 `--concurrency 1` 改为逐题运行。
- **结果目录**　默认保存在 `runs/` 下，目录名包含运行方式、模型和 Harness。可用 `--ids` 选择部分题目。更换题目范围、模型、数据版本或总轮次时，请用 `--out` 指定新的结果目录。

## 保存结果与自动评分

**正式评测默认自动评分。** 程序按题号和轮次将每条成功作答写入 `responses.jsonl`，并保存 `config.json` 和 `inputs.json`。模型只接收题面和按顺序排列的素材。准备输入、运行 `--check` 或作答尚未收齐时，程序不会下载评分文件。

本次所选题目在所有计划轮次都已作答后，程序才从匹配的 HF 版本下载 `annotations/` 到临时目录。核对数据版本、题号、题面和素材顺序后，[评分器](../bench/score.py) 在本机计算分数，无需调用裁判模型。评分结束会清理临时目录。使用 `--one-round` 时，只有最后一轮完成才触发评分。加上 `--no-score` 可只保存作答，跳过答案下载。

| 来源 | 作用 |
| --- | --- |
| GitHub 评分代码 | 解析模型输出、比较结果，计算满分或部分分 |
| HF `answers.jsonl` | 每道题的标准答案 |
| HF `rubrics.jsonl` | 难度及中文评分说明 |
| HF `rules.json`、`policy.json`、`rubric_version.txt` | 可执行规则、权重、容差、匹配参数和评分版本 |

评分文件都在 `annotations/` 下。拥有数据集读取权限的用户可以查看这些内容。分阶段下载可避免程序将它们放进作答请求。

## 复核与重新评分

`scores.jsonl` 保存逐题得分，`summary.json` 和 `summary.csv` 保存汇总指标，`pending.csv` 列出待复核项。无法判定的作答保留空分。退出码 2 表示作答或评分尚未完成，或结果只能暂定。视频评分器读取状态面板，无法独立核实动画与面板是否一致。

如果下载评分文件时网络中断，已保存的作答仍然有效。将 `RUN` 替换为结果目录名，运行以下命令即可重试，无需再次调用模型。使用自定义输入路径时，请附上原来的 `--data` 参数。

```bash
python run.py --score runs/RUN --rules-only
```

需要模型辅助复核时，在规则评分后、导入复核结果前按 [LLM 复核说明](judge.zh-CN.md)操作。[统一提示词](judge-prompt.md)要求在缺少必要证据时保留空分。

自动评分默认忽略已有复核和补充标注。首次复核时，将 `pending.csv` 复制为 `reviews.csv`，在 `score` 列填写 0 到 1 的分数，后续补充时保留已有记录。运行 `python run.py --score runs/RUN` 即可应用复核结果。重算会更新评分文件，原始作答保持不变。

## 汇总与导出

将 `RUN_A` 和 `RUN_B` 换成两个已完成的结果目录名。第二条命令可单独执行，用于打包其中一份作答。

```bash
python collect.py runs/RUN_A runs/RUN_B --out runs/main.csv
python submit.py runs/RUN_A
```

作答收齐后即可在本地生成 ZIP，评分前后均可。压缩包包含原始作答、作答附件和运行信息，排除评分文件，不会自动上传。复核文件可能包含标准答案，请勿公开。

### 如何解读指标

单轮的 `Pass@1` 对应论文主实验的满分率（SR）。多轮评测的 `Pass@1` 统计全部轮次中的每次作答。仅当 k 大于 1 时才会报告 `Pass@k` 和 `k/k Success`。

`collect.py` 可合并已完成评分的结果目录。题目与输入、数据版本、HF 提交版本、评分规则版本、评分引擎、复核模式和总轮次需一致。下表中的指标均以百分比表示，满分指单次作答得分为 1。

| 指标 | 含义 |
| --- | --- |
| Avg. Score | 每题先计算各轮的平均得分，再对所有题取平均，计入部分得分 |
| Pass@1 | 所有轮次的作答中，获得满分的比例 |
| Pass@k | 全部题目中，k 轮里至少有一轮获得满分的题目比例 |
| k/k Success | 全部题目中，k 轮均获得满分的题目比例 |
| Easy / Medium / Hard | 在各难度组内分别计算的 Pass@1 |

## 开发与测试

运行 `python -m unittest discover -v` 可测试模拟 API、断点续跑、媒体处理、命令行适配和离线评分。测试使用合成数据，无需真实密钥。
