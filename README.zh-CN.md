<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/wordmark-dark.svg">
    <img alt="InverseWorld" src="assets/wordmark.svg" width="420">
  </picture>
</p>

<p align="center">
  <strong>AI 能否求解物理世界中看似不可能的逆问题？</strong>
</p>

<p align="center">
  <a href="paper.pdf"><img src="assets/nav/paper.zh-CN.svg" alt="论文（PDF）" height="34"></a>
  <a href="https://huggingface.co/datasets/CongminZ/InverseWorld"><img src="assets/nav/dataset.zh-CN.svg" alt="数据集" height="34"></a>
  <a href="#快速开始"><img src="assets/nav/quick-start.zh-CN.svg" alt="快速开始" height="34"></a>
  <a href="docs/evaluation.zh-CN.md"><img src="assets/nav/guide.zh-CN.svg" alt="评测指南" height="34"></a>
  <a href="#保存结果与自动评分"><img src="assets/nav/scoring.zh-CN.svg" alt="评分方式" height="34"></a>
  <a href="README.md"><img src="assets/nav/language.zh-CN.svg" alt="English" height="34"></a>
</p>

<p align="center">只看窗帘的反光，能认出画面外的<strong>电影</strong>吗？只看小球的轨迹，能找出隐藏的<strong>钉子</strong>吗？</p>

![两幅合成示意图。左图展示窗帘上变化的反光，右图中小球的实际轨迹逐渐偏离虚线所示的自由摆动轨迹，图中标有三个候选钉位。](assets/traces.svg)

<details>
<summary><strong>试试右图</strong> · 钉子在 A、B 还是 C？</summary>

**B。** 题图的虚线表示小球自由摆动时的轨迹。摆绳碰到钉子后，小球绕钉子摆动，轨迹的半径随之变小。沿右侧这段圆弧补出一个圆，圆心恰好落在 B 点。

<p align="center">
  <img src="assets/pendulum.svg" width="445" alt="左侧蓝色圆弧以悬点为圆心，右侧橙色圆弧以钉子 B 为圆心。">
</p>

两幅图均为合成示意图。摆球小题专为本页设计，独立于正式题库。

</details>

## 逆向物理推理

面对不同物理过程留下的痕迹，同一个模型能从中还原多少隐藏信息？**InverseWorld** 用 **31 个任务族、100 道题**考察这种能力。每道题给出图像、录音或视频，明确要还原的目标，由模型自行判断该测量什么。同样是视频，识别电影可能要追踪窗帘变色的节奏，定位钉子则需要观察摆球轨迹的曲率。

| 恢复目标 | 代表问题 |
| --- | --- |
| **语义内容**<br><sub>11 个任务族 · 37 题</sub> | 根据手部动作和敲击声，能还原键盘上输入的单词吗？ |
| **空间构型**<br><sub>7 个任务族 · 27 题</sub> | 照片里所有的影子，能否由同一个远处的光源投射出来？ |
| **事件动态**<br><sub>8 个任务族 · 22 题</sub> | 只看干裂后的表面，能判断两条裂纹哪条先出现吗？ |
| **物体属性**<br><sub>5 个任务族 · 14 题</sub> | 听两段倒水录音，能估计两次倒出的水各是多少度吗？ |

<details>
<summary>查看全部 31 个任务族</summary>

- **语义内容**　碎纸文稿复原、键盘输入还原、书写内容还原、计算器输入还原、唇语识别、无声演奏识别、混合笔声辨识、窗帘反光识别电影、拨号音还原按键、无声演唱识别歌曲、桌面模拟钢琴辨曲。
- **空间构型**　路线几何关系推断、阴影物理一致性判断、折痕几何重建、隐藏钉位推断、内部空腔定位、扑克牌位置追踪、根据折痕识别原折叠形态。
- **事件动态**　乒乓球比分还原、电脑操作识别、遮挡下的动作识别、裂纹出现顺序判断、游戏过程重建、手指动作推断、标枪投掷距离估计、羽毛球飞行轨迹与落点预测。
- **物体属性**　水温估计、车型识别、容器内容物推断、食材识别、根据碰撞声推断物体数量。

</details>

## 快速开始

使用 **Python 3.9 或更高版本**，先用一张合成图片检查输入流程。这一步无需模型密钥或数据集权限。

```bash
git clone https://github.com/inverse-world/InverseWorld.git
cd InverseWorld
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python examples/make_demo.py
python run.py --backend gateway --data data/demo --check
```

Windows 用户可在 PowerShell 中用 `.venv\Scripts\Activate.ps1` 激活虚拟环境。示例只需生成一次。检查结果应显示 **1 道题、1 张图片、计划评测 3 轮**。[用自己的模型试跑示例并评分 →](docs/evaluation.zh-CN.md#试跑一道题)

## 运行正式评测

[完整数据集](https://huggingface.co/datasets/CongminZ/InverseWorld)目前为私有。获得读取权限后，执行 `hf auth login` 或设置 `HF_TOKEN`。以下命令会下载英文题面和作答素材，再在本地检查输入，全程不调用模型。

```bash
python run.py --download-only
python run.py --backend gateway --check
```

两种评测方式都会调用模型服务，可能产生费用。正式评测前请先确认服务商支持所需模态和工具。

| 配置说明 | 全部题目各答一次 |
| --- | --- |
| [使用工具的智能体](native/README.zh-CN.md) | `python run.py --model kimi --official --trials 1` |
| [直调模型 API](docs/evaluation.zh-CN.md#试跑一道题) | `python run.py --backend gateway --trials 1` |

[论文](paper.pdf)的主实验中，每个模型在各自的编程环境中**每题作答一次**。直调 API 只能接收文本回答，无法执行本地工具或回收生成的文件。报告成绩时请同时注明模型、Harness 和素材处理方式。

如果计划评测三轮，将 `--trials 1` 换成 `--one-round`，每轮执行一次。更换计划轮数时，用 `--out` 指定新目录。中断后重复原命令即可续跑。[查看轮次设置和输入格式 →](docs/evaluation.zh-CN.md#运行与续跑)

## 保存结果与自动评分

程序将每条作答写入 `responses.jsonl`。**所有计划轮次的作答收齐后**，再从 Hugging Face 下载对应版本的标准答案、评分说明和评分参数，由[本地评分器](bench/score.py)计算分数，无需调用裁判模型。使用 `--no-score` 可以暂缓下载答案和评分。

| 指标 | 含义 |
| --- | --- |
| **Pass@1** | 全部作答中获得满分的比例。只跑一轮时，对应论文中的满分率（SR）。 |
| **Avg. Score** | 所有题目的平均得分，计入部分还原的细节。 |
| **Pass@k** 和 **k/k Success** | 分别表示 k 轮中至少一次满分、每次都满分的题目比例。 |

逐条得分见 `scores.jsonl`，汇总指标见 `summary.csv`。报告成绩前，请检查 `pending.csv` 中是否还有待复核的作答。

[复核与重新评分](docs/evaluation.zh-CN.md#复核与重新评分) · [汇总与导出结果](docs/evaluation.zh-CN.md#汇总与导出) · [Harness 配置](native/README.zh-CN.md)
