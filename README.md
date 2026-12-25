# InverseWorld

English · [简体中文](README.zh-CN.md)

**How much hidden physical information can a multimodal model recover from indirect observations?**

A camera records a moving cord, but an obstacle hides part of its path. Can a model infer what lies behind the obstacle from the motion it can see? InverseWorld studies questions like this across images, audio and video.

The repository includes the **API runner, an offline scoring engine (`rules-3`) and a synthetic demo**. Evaluation inputs are available separately on Hugging Face. The organizers keep the official answers, per-question rules, scoring parameters and historical runs private.

## Quick start

Use Python 3.9 or later. Run these commands from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python examples/make_demo.py
python run.py --backend gateway --data data/demo --check
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell. Generate the demo once. The preflight should report one question, one image and three planned rounds. It makes no API calls.

### Run one question via Chat Completions

Copy [.env.example](.env.example) to `.env` and fill in these three values. The model must support image input for this demo.

```dotenv
INVERSEWORLD_BASE_URL=https://your-provider.example/v1
INVERSEWORLD_API_KEY=
INVERSEWORLD_MODEL=
```

Existing `WOWBENCH_*` settings remain supported. Use `INVERSEWORLD_*` for new configurations.

Use the API root, including its version suffix. The runner adds `/chat/completions`. Environment variables take precedence over `.env`. If the key is missing in an interactive terminal, the runner prompts for it privately.

```bash
python run.py --backend gateway --data data/demo --trials 1 --out runs/demo
```

This command sends the demo prompt and image to your provider and may incur charges. Check `runs/demo/responses.jsonl` for the answer. A completed run without references has status `ready_for_scoring`.

## Run a dataset

### Get the evaluation data

The default dataset is [CongminZ/InverseWorld](https://huggingface.co/datasets/CongminZ/InverseWorld). The first evaluation downloads the inputs to `data/evaluation/` if that directory is missing or empty. Subsequent runs reuse the local copy, including when resuming an interrupted evaluation.

**Access.** The data must be available on the Hub before the first download. While the repository is private, you need an account with read access. Run `hf auth login` once, or set `HF_TOKEN` in your environment or local `.env`. This is separate from your model provider's API key. Keep both credentials private.

To prepare the data without starting a harness or calling a model, run

```bash
python run.py --download-only
python run.py --backend gateway --check
```

`--check` stays offline. If the data is unavailable on the Hub, use an existing local package. To reproduce a particular Hub revision, download it into an empty directory with `python run.py --download-only --hf-revision TAG_OR_COMMIT --data data/pinned`, then add `--data data/pinned` to your evaluation command. Existing files are never updated in place.

### Local input format

You can place the input package in `data/evaluation/` yourself or pass a different local folder with `--data`.

```text
data/evaluation/
├── version.txt
├── questions.jsonl
└── media/
    └── ...
```

Use a nonempty version string and one UTF-8 JSON object per line. Each question needs a unique ID, an English prompt including the final answer format, and an ordered list of relative media paths. For example, the demo uses

```json
{"question_id":"demo","prompt":"Which half of the image is blue? End with LEFT or RIGHT.","media":["media/example.png"]}
```

Keep references and grading files outside the input package. Use only data you have permission to send to the selected provider.

```bash
# Complete the next unfinished round. Repeat for each subsequent round.
python run.py --backend gateway --one-round
```

- The default plan is three full rounds with up to three independent questions in flight. Omit `--one-round` to run all remaining rounds in sequence. Use `--trials 1` for a separate single-round experiment.
- Rerun the same command to resume. Successful responses are saved after each question. The runner pauses before the next round if any answers are missing. Lower `--concurrency` to reduce simultaneous requests.
- Use `--ids` to select questions and `--out` to choose a new folder for a different selection, model, input version or trial count. The default folder name under `runs/` includes the backend, model and harness.

### Choose the API route

| Route | Command | API credentials |
| --- | --- | --- |
| Direct Chat Completions | `python run.py --backend gateway --model MODEL_ID` | `INVERSEWORLD_BASE_URL` and `INVERSEWORLD_API_KEY` |
| Model's default CLI with the vendor API | `python run.py --model kimi --official` | Matching vendor key in `.env` |
| Model's default CLI with a compatible gateway | `python run.py --model kimi` | Gateway URL and key |
| Claude Code with a selected model | `python run.py --model kimi --harness cc` | Same routing rules as the default CLI |

Run `python run.py --profiles` for the configured models and `python run.py --help` for the full option list. Recognized model profiles select an API-backed CLI by default. Use `--backend gateway` to send a direct request even when a model ID matches a profile.

**Direct API.** The runner sends a single user message with the prompt and media in order. ZIP files expand into image and audio parts in archive order. Video defaults to `video_url`. If needed, use `--video frames-audio --fps 1` for sampled frames and the first audio track, or `--video frames` for silent frames. Sampling changes the observation and is recorded in the run. The direct route collects text responses. It cannot execute local tools or return generated files.

**API-backed CLI.** See [Harness setup](native/README.md) for vendor keys, model IDs and platform limits. CLIs can make many billable requests per question. Preflight checks local inputs only. Confirm that your endpoint accepts the model, modalities, reasoning settings and tools before running a full dataset.

## Save and score

Each run contains `config.json`, `inputs.json`, `responses.jsonl` and `summary.json`. Responses are indexed by `question_id` and `trial`. Failed attempts go to `errors.jsonl` when applicable. Keep run files private because they can include prompts, predictions and provider metadata.

To prepare a result ZIP **before scoring**, run the following command. It writes to `submissions/` locally and does not upload anything.

```bash
python submit.py runs/demo --data data/demo
```

### Offline scoring

Once you have responses, scoring runs locally without an API key or model calls. The [demo generator](examples/make_demo.py) creates a separate synthetic scoring package. Score the demo run above and export its results with

```bash
python run.py --score runs/demo --data data/demo-scoring --rules-only
python collect.py runs/demo --out runs/main.csv
```

**Official runs require a matching private scoring package.** The GitHub code and Hugging Face inputs let you collect predictions. They do not include the official references or grading rules. Without that package, stop at `ready_for_scoring` and retain the original run and attachments.

The [scorer](bench/score.py) supports exact and partial credit for text, structured responses, sequences, geometry and supported PNG/MP4 submissions. It reads `version.txt` and the files under `private/` in the scoring package. These include `labels.jsonl`, `rules.json`, `policy.json` and `rubric_version.txt`. The policy selects `rules-3` and supplies private parser settings. Older generic scoring packages still use `generic-v1`.

For organizers, place the private package in `data/scoring/`, keep the original inputs in `data/evaluation/`, and replace `RUN` with the result directory name. Install the optional visual dependencies when scoring media.

```bash
python -m pip install -r requirements-scoring.txt
python run.py --score runs/RUN --data data/scoring --rules-only
```

- `--rules-only` ignores `reviews.csv` and `annotations.jsonl`. Unresolved cases keep a null score and appear in `pending.csv`. Exit code 2 means the report is incomplete or provisional.
- To resolve pending cases, copy `pending.csv` to `reviews.csv` on the first review, enter scores from 0 to 1, and preserve previous reviews on later passes. Rerun without `--rules-only` to apply saved decisions. An unreadable attachment can require review. The MP4 extractor reads the displayed state panel and cannot independently verify the animation against it.
- Re-scoring replaces `scores.jsonl`, `pending.csv` and the JSON/CSV summaries, leaving raw responses unchanged. Keep grading outputs private because they can contain references. Only completed reports have final `metrics`.

`collect.py` combines completed runs with matching inputs, dataset and rubric versions, scoring engine, review mode and trial count. All metrics are percentages.

| Metric | Definition |
| --- | --- |
| Avg. Score | Mean per-question score across trials, including partial credit |
| Pass@1 | Fraction of all responses receiving full credit |
| Pass@k | Fraction of questions receiving full credit at least once in k trials |
| k/k Success | Fraction of questions receiving full credit in every trial |
| Easy / Medium / Hard | Pass@1 within each difficulty group |

## Development

Run `python -m unittest discover -v` to exercise the local API stub, resume behavior, media handling, CLI adapters and offline grading. Tests use synthetic data and require no provider credentials.
