# 用 LLM 复核规则无法判定的作答

[English](judge.md) · [完整 Judge Prompt](judge-prompt.md) · [实现代码](../judge.py)

默认评分在本地完成。只有规则评分后仍在 `pending.csv` 中的作答才进入这一步。作答期间不会调用 Judge。复核目录包含参考答案、评分细则和模型作答，请单独保管。

## 准备复核材料

如需保留历史报告，请在结果目录的副本上操作。将 `runs/RUN` 替换为已完成作答的目录，并使用与该次评测一致的数据版本。使用自定义路径时，`run.py --data` 指向评分数据，`judge.py export --data` 指向包含题目媒体的作答数据目录。

```bash
python run.py --score runs/RUN --rules-only
python judge.py export runs/RUN
```

第一条命令会重写评分报告。有待复核项时可能返回退出码 2。如果作答未收齐，请先补齐。没有待复核项时可直接结束。导出不会覆盖已有的 `judge/` 目录，重新开始前请先归档旧目录。

每个 `judge/<case_id>/` 包含提示词、题面、参考答案、评分细则、作答和相关附件。导出时省去作答模型信息、历史评分、规则建议分和复核意见。文本路线题附逐步参考状态，标注图题附原始视频末帧。其他原始题目素材通常不会附带。分享前请检查作答内容本身是否包含身份或敏感信息。请单独保存映射表 `judge/index.json`。如有附件采集警告或文件缺失，先核对原件。

## 选择复核方式

**本地独立子代理。** 每份作答使用新会话，只给该份材料的访问权限，不开放网络或其他结果目录。将下方的 `<CASE_DIR>` 替换为独立目录。补充实验使用这段启动指令和[同一份评分提示词](judge-prompt.md)。

```text
Grade only <CASE_DIR>. Read prompt.md and case.json there, follow that prompt. No other files except its listed images. Write the verdict to verdict.json in that directory. Return just the JSON.
```

**可选 API。** 在环境变量或本地 `.env` 设置独立的 `INVERSEWORLD_JUDGE_API_KEY`。以下命令会向指定的 Chat Completions 服务发送题面、参考答案、评分细则、作答和 PNG 证据，可能产生费用。请确认有权发送这些内容。含图任务需要使用支持视觉输入的模型。提交视频的作答会跳过并保留待复核状态。

```bash
python judge.py run runs/RUN --base-url https://provider.example/v1 --model MODEL_ID
```

服务支持时可追加 `--effort xhigh`。API 方式每份作答独立发送一条用户消息，不调用工具，与 Codex 子代理的执行环境有差别。配置保存在 `judge/session.json`，服务返回的模型名和用量保存在各目录的 `provider.json`。重复同一命令即可续跑，已有裁决的作答会跳过，包括证据不足的情况。返回格式无效时会停止。

## 导入裁决

先检查各目录的 `verdict.json`。四个字段为 `case_id`、`status`、`score` 和简短的 `reason`。可以评分时状态为 `scored`，分数取 0 到 1。缺少必要证据时状态为 `needs_review`，分数填 `null`。

```bash
python judge.py apply runs/RUN
python run.py --score runs/RUN
```

导入时，已判分的裁决以 `ai_review` 写入 `reviews.csv`，保留原有的非空评分。仍有未决项时导入返回退出码 2，此时也请运行第二条命令。剩余作答可按[复核说明](evaluation.zh-CN.md#复核与重新评分)处理。只有明确未按要求提交文件且细则规定零分时，才可因缺交记零。缺少核验材料时保留空分。重新评分后若要再次导入，先生成一次纯规则评分报告。

## 70 份历史作答的补充实验

这次复核在论文主实验之后进行，论文成绩保持原样。首轮 800 份作答中，`rules-3` 直接判定了 730 份，剩余 70 份涉及 19 道题，评分细则版本为 `v2-feishu-1747`。

每份最终裁决均来自独立的 Codex 子代理，模型为 `gpt-6.2-sol`，推理强度为 `xhigh`，不继承主会话。温度、top-p、随机种子和输出上限由客户端管理，未手动设置。两份路线题最初缺少逐步参考状态，补齐后使用新的子代理复核。每份作答只取一份最终裁决，与历史 AI 辅助复核分比较。评分范围为 0 到 1，分数一致的绝对容差为 1e-8。

| 指标 | 结果 |
| --- | ---: |
| Judge 给出分数 | 60/70（85.7%） |
| 已判分作答中分数一致 | 56/60（93.3%） |
| 平均绝对分差 | 0.0158 |
| 是否满分的判断一致 | 60/60（其中仅 2 份满分） |
| 证据不足 | 10/70 |

3 处分歧涉及游戏类型的分类粒度，1 处涉及轨迹走势。10 份未决作答都需核对无声视频中实际演唱的歌词，现有材料缺少相应片段的参考文本。一致项中有 7 份适用明确的缺交文件零分条款。另有 5 份作答与 Judge 使用同一模型。以上统计反映特定复核子集与历史评分的一致性，不能据此认定 Judge 的准确率或排除同模型偏差。
