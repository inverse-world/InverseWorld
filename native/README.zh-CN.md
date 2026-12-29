# 通过 Harness 调用 API

[English](README.md) · 简体中文 · [返回使用说明](../README.zh-CN.md)

如果希望模型通过命令行工具读取素材、调用工具，可以使用内置的 Harness 配置。每道题都使用独立的临时工作目录和命令行配置，目录里会放入该题的作答素材。API 调用由所选服务商计费。

| 模型参数 | 默认 Harness | 官方接口密钥变量 | 请求的推理强度 |
| --- | --- | --- | --- |
| `gemini` | Antigravity CLI | `GEMINI_API_KEY` | xhigh |
| `kimi` | Kimi Code CLI | `KIMI_MODEL_API_KEY` | max |
| `qwen` | Qwen Code | `DASHSCOPE_API_KEY` | xhigh |
| `minimax` | MiniMax Code | `MINIMAX_API_KEY` | max |
| `deepseek` | DeepSeek Harness | `DEEPSEEK_API_KEY` | max |
| `glm` | ZCode | `ZCODE_API_KEY` | max |
| `hy4` | Claude Code | `TOKENHUB_API_KEY` | high |

## 选择接口

使用 `--official` 可指定厂商官方 API。省略该参数时，如果设置了 `INVERSEWORLD_BASE_URL`，程序会使用该网关及 `INVERSEWORLD_API_KEY`。如果没有设置网关地址，程序默认使用厂商接口。Gemini 始终使用官方 API。

在终端运行 `python run.py` 可通过菜单选择模型、客户端、接口地址和并发数。在地址提示处按回车会保留当前接口和密钥来源。Kimi 默认使用 `https://api.moonshot.cn/v1`。如需使用 Kimi Coding，可设置 `INVERSEWORLD_BASE_URL=https://api.kimi.com/coding/v1`，并将密钥填入 `INVERSEWORLD_API_KEY`。指定 `--model` 会跳过设置菜单。并发数默认为 3，可设置为 1 至 64。

[profiles.py](../bench/profiles.py) 列出了内置的模型 ID 和各地区接口地址。例如，DeepSeek 官方接口默认使用 `deepseek-flash` 别名。若需指定模型版本，可用 `--model-id` 传入服务商提供的准确 ID。合并评测结果前，请核对服务商实际返回的模型 ID。

在仓库根目录执行以下命令。试跑命令使用[快速开始](../README.zh-CN.md#快速开始)中生成的合成示例。

```bash
# 离线检查本地输入，无需安装命令行工具，也不会访问模型接口
python run.py --model kimi --official --data data/demo --check

# 可选。提前安装所选命令行工具，不发送题目
python run.py --model kimi --install-only

# 以下两条试跑命令会调用 API，可能产生费用
python run.py --model kimi --official --data data/demo --trials 1 --out runs/kimi-demo
python run.py --model kimi --harness cc --data data/demo --trials 1 --out runs/kimi-cc-demo
```

指定 `--harness cc` 后，程序会使用 Claude Code，并保留所选模型对应的推理强度。本地适配器将 Messages 请求转换为 Chat Completions 请求。Gemini 默认通过 Antigravity 直接调用 Gemini API。

结果中的推理强度表示程序向服务商请求的档位。模型版本、推理档位、多模态输入、联网搜索和其他工具能否实际使用，取决于服务商、命令行工具版本及权限。

## 用 Claude Code 无人值守评测

在仓库根目录配置好模型的 API 密钥和数据访问权限后，运行以下命令即可完成一轮。使用兼容网关时，在 `.env` 中填写 `INVERSEWORLD_BASE_URL` 和 `INVERSEWORLD_API_KEY`。

```bash
python run.py --model glm --harness cc --trials 1 --out runs/glm-cc-v21
```

可将 `glm` 换为 `kimi`、`qwen`、`minimax`、`deepseek` 或 `hy4`，同时换用对应的输出目录。省略 `--harness cc` 即使用默认客户端。重复同一命令会跳过已保存的答案。新版工具权限和统计方式有变化，请为新实验使用独立目录，保留旧结果。

每题独立运行，无需逐条确认。macOS 本地评测将上述客户端及其子进程放入系统沙箱，临时工作区和配置目录可写，网络仅连本题的本机转发器。Claude Code 在其中可直接读写文件、搜索和运行 Bash，包括 Python 脚本、管道、重定向及音视频题的 FFmpeg。沙箱启动失败会报错退出。可选 Docker 模式以非 root 用户在独立容器内运行，网络策略与 macOS 不同。其他本机环境保留客户端的权限检查，部分命令可能被拒绝。

## 工具记录

每道已保存的作答在 `responses.jsonl` 中包含 `tool_events` 和 `tool_stats`。同一作答中，相同调用 ID 的历史消息、启动、完成和拒绝事件合并一次。权限拒绝优先于通用失败，换一个 ID 重试则单独计算。命令参数、工具输出和原始调用 ID 均不写入工具日志。

- `calls` 为独立工具调用数。`succeeded`、`failed`、`denied`、`unknown` 分别表示成功、执行失败、拒绝和结果未知。`permission_denials` 与 `denied` 一致。API 请求数和权限检查次数另计。
- 缺少调用 ID 或结果证据时，无法确定的总数记为 `null`。每次保存后，`tool_summary.json` 会按指标更新合计和有记录的作答数 `responses_measured`。对比时请同时报告覆盖量和 `config.json` 中的 `tool_policy`。旧记录无法补算缺失的权限信息。

## 运行环境

- **安装依赖**　默认在本机运行。程序会查找已安装的命令行工具，或将所需工具及依赖安装到项目的 `.harness/` 目录。Claude Code 和 macOS 上上述各模型的默认客户端均使用项目管理的版本。首次使用可能需要联网下载。
- **文件访问**　模型可能调用本地工具。临时工作目录无法完全隔离主机，建议使用只含必要文件的独立环境，并确认数据来源可信。
- **费用控制**　一道题可能触发多次模型调用。建议先用 `--ids` 试跑少量题目，使用 `--concurrency 1` 可以逐题运行。
- **可选 Docker 环境**　需要容器时，在仓库根目录构建对应镜像，再加上 `--docker`。容器模式收集文本回答，需要回收生成文件的任务请使用支持该功能的本地命令行工具。

```bash
docker build --target kimi -t eval-kimi:local native/
python run.py --model kimi --docker --data data/demo --trials 1 --out runs/kimi-docker-demo
```

评测结束后，可删除项目内的 `.harness/` 缓存来清理下载的运行环境。后续如需续跑，请保留 `runs/`、原始输入文件和所用的工具版本信息。
