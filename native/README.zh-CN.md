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

## 运行环境

- **安装依赖**　默认在本机运行。程序会查找已安装的命令行工具，或将所需工具及依赖安装到项目的 `.harness/` 目录。Claude Code 使用项目管理的运行环境，macOS 上的 MiniMax Code 也如此。首次使用可能需要联网下载。
- **文件访问**　模型可能调用本地工具。临时工作目录无法完全隔离主机，建议使用只含必要文件的独立环境，并确认数据来源可信。部分媒体工具依赖 macOS 沙箱，不同系统上的可用功能可能有差异。
- **费用控制**　一道题可能触发多次模型调用。建议先用 `--ids` 试跑少量题目，使用 `--concurrency 1` 可以逐题运行。
- **可选 Docker 环境**　需要容器时，在仓库根目录构建对应镜像，再加上 `--docker`。容器模式收集文本回答，需要回收生成文件的任务请使用支持该功能的本地命令行工具。

```bash
docker build --target kimi -t eval-kimi:local native/
python run.py --model kimi --docker --data data/demo --trials 1 --out runs/kimi-docker-demo
```

评测结束后，可删除项目内的 `.harness/` 缓存来清理下载的运行环境。后续如需续跑，请保留 `runs/`、原始输入文件和所用的工具版本信息。
