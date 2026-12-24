# API-backed harnesses

English · [简体中文](README.zh-CN.md)

Use a profile when the model should work through a CLI and its tools. Each question starts in its own temporary workspace with a separate CLI profile and the question's input files. API usage is billed by your chosen endpoint.

| Profile | Default CLI | Vendor key | Requested effort |
| --- | --- | --- | --- |
| `gemini` | Antigravity CLI | `GEMINI_API_KEY` | xhigh |
| `kimi` | Kimi Code CLI | `KIMI_MODEL_API_KEY` | max |
| `qwen` | Qwen Code | `DASHSCOPE_API_KEY` | xhigh |
| `minimax` | MiniMax Code | `MINIMAX_API_KEY` | max |
| `deepseek` | DeepSeek Harness | `DEEPSEEK_API_KEY` | max |
| `glm` | ZCode | `ZCODE_API_KEY` | max |
| `hy4` | Claude Code | `TOKENHUB_API_KEY` | high |

## Select a route

Use `--official` for the configured vendor endpoint. Without that flag, a configured `INVERSEWORLD_BASE_URL` selects your gateway and `INVERSEWORLD_API_KEY`. With no gateway URL the vendor route is the default. Gemini always uses its vendor API.

Check [profiles.py](../bench/profiles.py) for the configured model IDs and regional endpoints. For example, the DeepSeek vendor route uses the `deepseek-flash` alias. Pass `--model-id` for the exact model snapshot your service exposes. Inspect the returned model IDs before combining results.

```bash
# Validate local inputs without installing a CLI or contacting a provider.
python run.py --model kimi --official --data data/demo --check

# Optional. Prepare the selected CLI in advance, without sending questions.
python run.py --model kimi --install-only

# Billable examples using the synthetic dataset from the quick start.
python run.py --model kimi --official --data data/demo --trials 1 --out runs/kimi-demo
python run.py --model kimi --harness cc --data data/demo --trials 1 --out runs/kimi-cc-demo
```

Use `--harness cc` to select Claude Code while retaining the chosen model's reasoning setting. A local adapter translates Messages requests to Chat Completions. The default Antigravity route uses the Gemini API directly. Availability of a model, reasoning level, media type, web search or tool depends on the provider, CLI version and permissions. A requested effort in the result records what the runner asked for.

## Runtime and isolation

- Local execution is the default. The runner looks for an existing CLI or prepares the selected tool and its dependencies in `.harness/`. Claude Code and MiniMax Code on macOS use managed runtimes. First use may require downloads.
- Native agents may run tools locally. Use trusted data and a dedicated environment without unrelated sensitive files. A temporary working directory alone does not isolate the host. Some media tools use macOS-specific sandboxing, so capabilities differ across systems.
- A single question can trigger multiple model calls. Check a small selection before a full run. Use `--concurrency 1` to run serially.
- Docker is optional. To use a prebuilt image, build the selected stage from this subdirectory and pass `--docker`. Docker runs collect text responses. Use the local CLI for supported file-output tasks.

```bash
docker build --target kimi -t eval-kimi:local native/
python run.py --model kimi --docker --data data/demo --trials 1 --out runs/kimi-docker-demo
```

To remove downloaded runtimes after a run, delete the project-local `.harness/` cache. Keep `runs/` and the same input files for resuming.
