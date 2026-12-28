# Optional LLM-as-a-judge review

[中文](judge.zh-CN.md) · [Exact judge prompt](judge-prompt.md) · [Implementation](../judge.py)

The default scorer runs locally. This separate step reviews only submissions left in `pending.csv` by the rules. It never runs while a model is answering. Keep the review data private. Each case contains an answer key, a rubric and a submission.

## Prepare cases

Work on a copy if you need to preserve an earlier report. Replace `runs/RUN` with a completed run. Use the matching dataset revision. For custom paths, pass the scoring dataset to `run.py --data` and the directory containing the evaluation media to `judge.py export --data`.

```bash
python run.py --score runs/RUN --rules-only
python judge.py export runs/RUN
```

The first command rewrites the score reports and can return exit code 2 for pending cases. Stop if answers are missing. If there are no pending cases, no review is needed. Export refuses to overwrite an existing `judge/` directory. Archive it before starting a new review.

Each `judge/<case_id>/` contains the prompt, case JSON and relevant files. The export omits respondent metadata, previous grades, rule suggestions and review notes. It includes per-step reference states for text routes and original video end frames for image annotations. The original question media are not generally included. Inspect the submission for self-identification or other sensitive content before sharing. Keep `judge/index.json` separate. Investigate attachment warnings and missing files before proceeding.

## Choose one review method

**Isolated local agent.** Give each agent access to a single case in a fresh context, without network access or other runs. Put its verdict in that case directory. Replace `<CASE_DIR>` with the isolated path. The pilot used this instruction with [rubric review v1](judge-prompt.md).

```text
Grade only <CASE_DIR>. Read prompt.md and case.json there, follow that prompt. No other files except its listed images. Write the verdict to verdict.json in that directory. Return just the JSON.
```

**Optional API.** Set `INVERSEWORLD_JUDGE_API_KEY` in the environment or local `.env`. Use an authorized Chat Completions endpoint. This explicit command sends the reference, rubric, question, answer and any PNG evidence to the provider. It can incur charges. Use a vision-capable model for PNGs. Video submissions are skipped and remain pending.

```bash
python judge.py run runs/RUN --base-url https://provider.example/v1 --model MODEL_ID
```

Add `--effort xhigh` only if supported. The API path uses one independent user message per case without tools. It does not recreate a Codex agent session. Configuration is saved in `judge/session.json` and provider model and usage metadata in each `provider.json` when available. Repeat the same command to resume. Completed verdicts are skipped, including abstentions. A malformed response stops the run.

## Import decisions

Inspect the verdicts first. Each `verdict.json` must contain exactly `case_id`, `status`, `score` and a short `reason`. A scored case uses a numeric value from 0 to 1. When evidence is insufficient, use `"status": "needs_review"` and `"score": null`.

```bash
python judge.py apply runs/RUN
python run.py --score runs/RUN
```

Import adds resolved decisions to `reviews.csv` as `ai_review` and preserves existing scored rows. Exit code 2 from import means some cases still need attention. Run the second command even then. Follow the [review guide](evaluation.md#review-and-re-score) to adjudicate the remainder. Keep missing evidence distinct from a confirmed missing deliverable that earns zero under its rubric. For another import after re-scoring, first regenerate the rules-only report.

## Follow-up on 70 historical submissions

This check was conducted after the main experiment. The published scores remain unchanged. Of 800 first-round responses, 730 were resolved by `rules-3`. The remaining 70 responses covered 19 questions under rubric `v2-feishu-1747`.

Each final verdict came from a fresh Codex subagent using `gpt-6.2-sol`, reasoning effort `xhigh`, with no inherited conversation. Temperature, top-p, sampling seed and output limit were left to the client. Two incomplete route packets were replaced and reviewed by fresh agents after adding the missing reference states. We compared one verdict per response with the earlier AI-assisted review, using an absolute score tolerance of 1e-8 on the 0–1 scale.

| Measure | Result |
| --- | ---: |
| Scored by the judge | 60/70 (85.7%) |
| Matching scores among scored cases | 56/60 (93.3%) |
| Mean absolute score difference | 0.0158 |
| Matching full-credit decisions | 60/60 (only 2 full-credit cases) |
| Insufficient evidence | 10/70 |

Three differences concerned the specificity of game genres and one concerned a trajectory. All ten abstentions required checking the lyrics actually performed in a silent clip. The corresponding reference excerpts were unavailable. Seven agreements followed an explicit missing-file rule. Five answers came from the same model as the judge. These figures measure agreement with prior reviews on a selected subset. They cannot establish judge accuracy or independence from model-family effects.
