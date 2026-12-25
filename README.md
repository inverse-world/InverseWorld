# InverseWorld

English · [简体中文](README.zh-CN.md)

**How much hidden physical information can a multimodal model recover from indirect observations?**

A camera records a moving cord, but an obstacle hides part of its path. Can a model infer what lies behind the obstacle from the motion it can see? InverseWorld studies questions like this across images, audio and video.

The repository includes the **API runner, an offline scoring engine (`rules-3`) and a synthetic demo**. The [Hugging Face dataset](https://huggingface.co/datasets/CongminZ/InverseWorld) holds the inputs and a separate set of references, rubrics and scoring parameters. The runner fetches the latter only after all planned responses have been saved.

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

**Access.** The dataset is private. You need an account with read access for both the input and scoring downloads. Run `hf auth login` once, or set `HF_TOKEN` in your environment or local `.env`. This is separate from your model provider's API key. Keep both credentials private.

To prepare the data without starting a harness or calling a model, run

```bash
python run.py --download-only
python run.py --backend gateway --check
```

`--check` stays offline. To reproduce a particular Hub revision, download it into an empty directory with `python run.py --download-only --hf-revision TAG_OR_COMMIT --data data/pinned`, then add `--data data/pinned` to your evaluation command. Existing files are never updated in place.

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

Use the input-only download above. A full Hub clone includes the answers. Keep references and previous runs outside the agent workspace. Do not look up benchmark questions or answer keys during evaluation. A local CLI can have your account's filesystem permissions. Use an isolated environment if access must be enforced. Only send authorized data to your provider.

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

**Official runs score automatically.** Each successful response is saved to `responses.jsonl` by question ID and trial, alongside `config.json` and `inputs.json`. Only the prompt and ordered media go to the model. The input download, `--check` and unfinished rounds do not fetch grading files.

Once all selected questions in every planned round have valid responses, the runner fetches `annotations/` from the matching Hub revision into a temporary directory. It checks dataset version, IDs, prompts and media order. The [scorer](bench/score.py) computes scores locally, without a judge API. The temporary directory is removed after scoring. With `--one-round`, only the last planned round triggers grading. Use `--no-score` to save responses without fetching answers.

| Source | Role |
| --- | --- |
| GitHub scoring code | Parse model outputs, compare evidence and compute full or partial credit |
| HF `answers.jsonl` | Reference target for each question |
| HF `rubrics.jsonl` | Difficulty and human-readable grading criteria in Chinese |
| HF `rules.json`, `policy.json`, `rubric_version.txt` | Executable rules, weights, tolerances, matching profiles and version |

The scoring files are under `annotations/`. Anyone with read access to the dataset can inspect them. The staged download keeps them out of the runner's model requests.

### Results and re-scoring

See `scores.jsonl` for individual scores, `summary.json` and `summary.csv` for metrics, and `pending.csv` for unresolved cases. Pending scores remain null. Exit code 2 means the run is incomplete or provisional. The video grader reads the state panel and cannot independently verify the animation against it.

If a grading download fails, the raw responses remain saved. Replace `RUN` with the run directory name to retry without model calls. For a custom input path, repeat the original `--data` option.

```bash
python run.py --score runs/RUN --rules-only
```

Automatic scoring ignores prior reviews and annotations. To resolve pending items, copy `pending.csv` to `reviews.csv` on the first review, enter scores from 0 to 1 and preserve earlier decisions on later passes. Run `python run.py --score runs/RUN` without `--rules-only` to apply them. Re-scoring updates the reports and leaves the original responses unchanged.

**Synthetic demo.** The demo uses a separate local scoring package and works without Hub access. The same `--data` option accepts existing standalone packages with `private/labels.jsonl`.

```bash
python run.py --score runs/demo --data data/demo-scoring --rules-only
python collect.py runs/demo --out runs/main.csv
```

**Export.** Run `python submit.py runs/RUN` to create a local ZIP of completed predictions, attachments and run metadata, before or after grading. It excludes grading files and does not upload the archive. Review files can contain reference answers. Keep them private.

`collect.py` combines completed runs with matching inputs, dataset and Hub revisions, grading version, engine, review mode and trial count. All metrics are percentages.

| Metric | Definition |
| --- | --- |
| Avg. Score | Mean per-question score across trials, including partial credit |
| Pass@1 | Fraction of all responses receiving full credit |
| Pass@k | Fraction of questions receiving full credit at least once in k trials |
| k/k Success | Fraction of questions receiving full credit in every trial |
| Easy / Medium / Hard | Pass@1 within each difficulty group |

## Development

Run `python -m unittest discover -v` to exercise the local API stub, resume behavior, media handling, CLI adapters and offline grading. Tests use synthetic data and require no provider credentials.
