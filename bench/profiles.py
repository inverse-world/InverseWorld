"""Model defaults and executable selection are independent. Keep provider keys out of CLI profiles."""

import re
from typing import NamedTuple


class Model(NamedTuple):
    label: str
    api_id: str
    default_harness: str
    max_effort: str
    official_key: str
    official_base: str
    official_id: str = ""
    video_input: bool = False


class Harness(NamedTuple):
    label: str
    binary: str
    docker_stage: str


MODELS = {
    "gemini": Model(
        "Gemini 4 Neon",
        "gemini-4-neon",
        "antigravity",
        "xhigh",
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    ),
    "kimi": Model(
        "Kimi K3.1 Pro",
        "kimi-k3.1-pro",
        "kimi",
        "max",
        "KIMI_MODEL_API_KEY",
        "https://api.kimi.com/coding/v1",
    ),
    "qwen": Model(
        "Qwen4-Max",
        "qwen4-max",
        "qwen",
        "xhigh",
        "DASHSCOPE_API_KEY",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
        video_input=True,
    ),
    "minimax": Model(
        "MiniMax M4",
        "MiniMax-M4",
        "minimax",
        "max",
        "MINIMAX_API_KEY",
        "https://api.minimax.io/v1",
        video_input=True,
    ),
    "deepseek": Model(
        "DeepSeek-V4.1-Flash-1214",
        "deepseek-v4.1-flash-1214",
        "deepseek",
        "max",
        "DEEPSEEK_API_KEY",
        "https://api.deepseek.com/v1",
        "deepseek-flash",
    ),
    "glm": Model(
        "GLM-5.4",
        "glm-5.4",
        "zcode",
        "max",
        "ZCODE_API_KEY",
        "https://open.bigmodel.cn/api/paas/v4",
        video_input=True,
    ),
    "hy4": Model(
        "Tencent Hy4",
        "hy4",
        "claude",
        "high",
        "TOKENHUB_API_KEY",
        "https://tokenhub.tencentcloudmaas.com/v1",
    ),
}

HARNESSES = {
    "antigravity": Harness("Antigravity CLI", "agy", "gemini"),
    "kimi": Harness("Kimi Code CLI", "kimi", "kimi"),
    "qwen": Harness("Qwen Code", "qwen", "qwen"),
    "minimax": Harness("MiniMax Code", "mcode", "minimax"),
    "deepseek": Harness("DeepSeek Harness", "dsh", "deepseek"),
    "zcode": Harness("ZCode", "zcode", "glm"),
    "claude": Harness("Claude Code", "claude", "hy4"),
}


def model_key(value):
    if value and value.strip():
        for key, m in MODELS.items():
            if value.strip().lower() in {
                key,
                m.api_id.lower(),
                m.label.lower(),
                m.official_id.lower(),
            }:
                return key
    return None


def harness_key(value):
    if value:
        if value.lower() in ("cc", "claude-code"):
            return "claude"

        def clean(s):
            return re.sub(r"[ _-]", "", s.lower()).removesuffix("cli")

        for key, h in HARNESSES.items():
            if clean(value) in {clean(key), clean(h.binary), clean(h.label)}:
                return key
    return None


def harness_choices(model):
    default = MODELS[model].default_harness
    return {default: HARNESSES[default], "claude": HARNESSES["claude"]}


def result_name(cfg):
    return cfg.get("run_name") or f"{cfg.get('display_name', cfg['model_name'])} + {cfg['harness']}"
