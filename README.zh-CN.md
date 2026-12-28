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

<p align="center">
  <a href="https://inverse-world.github.io/InverseWorld/">项目主页</a> ·
  <a href="https://inverse-world.github.io/InverseWorld/#leaderboard">排行榜</a> ·
  <a href="#社区征题"><strong>社区征题</strong></a> ·
  <a href="#功能与计划">功能计划</a> ·
  <a href="#引用">引用</a>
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

## 社区征题

船已经驶出画面，只看水面留下的尾迹，能推断它刚才向哪边转弯吗？我们欢迎这类需要模型自行判断**该测量什么**，再从物理线索中反推隐藏信息的新问题。

- **有想法**　欢迎在 [GitHub Issue 公开讨论](https://github.com/inverse-world/InverseWorld/issues/new?template=problem-idea.yml)。说清楚模型能观察到什么、需要还原什么即可，不用先准备素材。
- **有完整题目**　请私下发到 [desp.zcm@sjtu.edu.cn](mailto:desp.zcm@sjtu.edu.cn?subject=%5BInverseWorld%5D%20%E9%A2%98%E7%9B%AE%E6%8A%95%E7%A8%BF&body=%E9%A2%98%E7%9B%AE%E5%90%8D%E7%A7%B0%0A%0A%E7%BB%99%E6%A8%A1%E5%9E%8B%E7%9A%84%E9%A2%98%E9%9D%A2%E5%92%8C%E4%BD%9C%E7%AD%94%E7%B4%A0%E6%9D%90%0A%0A%E9%9A%90%E8%97%8F%E7%9B%AE%E6%A0%87%E5%92%8C%E5%8F%AF%E5%88%A9%E7%94%A8%E7%9A%84%E7%89%A9%E7%90%86%E7%BA%BF%E7%B4%A2%0A%0A%E5%8F%82%E8%80%83%E7%AD%94%E6%A1%88%E5%92%8C%E6%A0%B8%E9%AA%8C%E6%96%B9%E5%BC%8F%EF%BC%88%E4%BB%85%E7%A7%81%E4%B8%8B%E6%8F%90%E4%BE%9B%EF%BC%89%0A%0A%E7%B4%A0%E6%9D%90%E6%9D%A5%E6%BA%90%E5%8F%8A%E4%BD%BF%E7%94%A8%E6%9D%83%E9%99%90%0A%0A%E7%BD%B2%E5%90%8D%E5%81%8F%E5%A5%BD%EF%BC%88%E5%8F%AF%E9%80%89%EF%BC%89%0A)，将题面和作答素材与答案及核验依据分开。请勿在公开 Issue 中上传答案或原始文件。

[投稿说明与示例](CONTRIBUTING.md#中文投稿说明) · [浏览社区提案](https://github.com/inverse-world/InverseWorld/issues?q=is%3Aissue%20%22Problem%20idea%22%20in%3Atitle)

## 功能与计划

- [x] 在[项目主页](https://inverse-world.github.io/InverseWorld/)体验样题，比较八个模型的表现。
- [x] 用[评测工具](docs/evaluation.zh-CN.md)在本地运行评测、断点续跑和自动评分。
- [x] 通过 GitHub 表单提交题目构想或功能建议。

**TODO · 欢迎讨论**

- [ ] 基于社区提出的新物理线索扩展任务族。
- [ ] 提供本地检查工具，提示文件名、元数据或音视频轨道中可能泄露答案的内容。
- [ ] 支持社区提交可复现的模型评测结果，供排行榜审核。

[提交功能建议](https://github.com/inverse-world/InverseWorld/issues/new?template=feature-request.yml) · [查看现有 Issue](https://github.com/inverse-world/InverseWorld/issues)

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
| [指定模型使用 Claude Code](native/README.zh-CN.md) | `python run.py --model glm --harness cc --trials 1` |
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

规则无法判定时，可用[可选的 LLM 复核流程](docs/judge.zh-CN.md)和[统一的 Judge Prompt](docs/judge-prompt.md)。文档附有针对 70 份历史作答的补充实验。默认评分流程不会调用 Judge。

[复核与重新评分](docs/evaluation.zh-CN.md#复核与重新评分) · [汇总与导出结果](docs/evaluation.zh-CN.md#汇总与导出) · [Harness 配置](native/README.zh-CN.md)

## 引用

如果你的研究使用了 InverseWorld，欢迎引用我们的[论文](paper.pdf)。可在[官网复制 BibTeX](https://inverse-world.github.io/InverseWorld/#citation)，也可[下载 .bib 文件](https://inverse-world.github.io/InverseWorld/assets/inverseworld.bib)。

```bibtex
@misc{zheng2026inverseworld,
  title  = {{InverseWorld}: Can {AI} Solve Seemingly Impossible
            Inverse Problems in the Physical World?},
  author = {Zheng, Congmin and Zhu, Jiachen and Shan, Rong and
            Lin, Yidan and Chen, Jingru and Lin, Yuhao and
            Ma, Xinbei and Li, Jiaze and Zhang, Weiming and
            Yao, Zhiyuan and Zhou, Chenyu and Yu, Yong and
            Liu, Weiwen and Lin, Jianghao and Zhang, Weinan},
  year   = {2026},
  howpublished = {\url{https://inverse-world.github.io/InverseWorld/}}
}
```
