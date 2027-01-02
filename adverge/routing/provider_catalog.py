"""Provider catalog and API protocols for the routing surface (provider seam).

The catalog is data, not a provider probe: each row names an endpoint and the
protocol the endpoint speaks. Nothing here makes a network call. A catalog row
pre-fills a form; the operator may always override the address, and a provider
that is not listed is added through the custom form.

The free-model providers the operator actually uses (OpenRouter, NVIDIA, AMD,
Token Harbour, Cline) are present so a free model is one selection away. The
catalog carries no keys and no model values: a key is written through the
credential seam, and a model list is either fetched or typed.

The local presets (`ollama`, `llamacpp`, `vllm`, `magnitude`, `strata`) are the
same kind of row, not a second mechanism: they name the loopback endpoint a
local engine normally listens on, speak `openai-chat`, and require no key. They
are data for the form; whether one of those engines is actually running is
answered by `adverge/routing/local_discovery.py`, which is never consulted from
here.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

PROTOCOLS: List[Dict[str, str]] = [
    {"id": "openai-chat", "label": "OpenAI Chat Completions"},
    {"id": "openai-responses", "label": "OpenAI Responses"},
    {"id": "anthropic-messages", "label": "Messages (wire protocol)"},
]
PROTOCOL_IDS = tuple(row["id"] for row in PROTOCOLS)
DEFAULT_PROTOCOL = "openai-chat"


def protocol_label(protocol_id: str) -> str:
    for row in PROTOCOLS:
        if row["id"] == protocol_id:
            return row["label"]
    return protocol_id or "—"


def key_env_for(provider_id: str) -> str:
    """Derive the environment name a provider conventionally reads.

    ``token-habour`` becomes ``TOKEN_HABOUR_API_KEY``; the derivation is the
    same one the form shows, so a record created from the catalog and a record
    typed by hand agree on the variable name.
    """
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in str(provider_id).upper())
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return (cleaned or "PROVIDER") + "_API_KEY"


CATALOG: List[Dict[str, Any]] = [
    {"id": "deepseek", "label": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
     "protocol": "openai-chat", "api_key_env": "DEEPSEEK_API_KEY"},
    {"id": "openai", "label": "OpenAI", "base_url": "https://api.openai.com/v1",
     "protocol": "openai-chat", "api_key_env": "OPENAI_API_KEY"},
    # PART 413: the Anthropic preset is retired with the vendor. A preset whose
    # every model `build_record` now refuses would be an option that cannot be
    # saved, and offering it would be the product telling an operator to try
    # something the next screen rejects. The `anthropic-messages` *protocol*
    # stays: it names a JSON shape, and a non-excluded model reached through an
    # Anthropic-compatible gateway is a protocol choice, not a vendor one.
    {"id": "openrouter", "label": "OpenRouter", "base_url": "https://openrouter.ai/api/v1",
     "protocol": "openai-chat", "api_key_env": "OPENROUTER_API_KEY"},
    {"id": "nvidia", "label": "NVIDIA", "base_url": "https://integrate.api.nvidia.com/v1",
     "protocol": "openai-chat", "api_key_env": "NVIDIA_API_KEY"},
    {"id": "amd", "label": "AMD", "base_url": "https://developer.amd.com.cn/radeon/api/v1",
     "protocol": "openai-chat", "api_key_env": "AMD_API_KEY"},
    {"id": "token-habour", "label": "Token Harbour",
     "base_url": "https://tokenharbor.ai/v1", "protocol": "openai-chat",
     "api_key_env": "TOKEN_HABOUR_API_KEY"},
    {"id": "cline", "label": "Cline", "base_url": "https://api.cline.bot/api/v1",
     "protocol": "openai-chat", "api_key_env": "CLINE_API_KEY"},
    {"id": "google", "label": "Google Gemini",
     "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
     "protocol": "openai-chat", "api_key_env": "GEMINI_API_KEY"},
    {"id": "groq", "label": "Groq", "base_url": "https://api.groq.com/openai/v1",
     "protocol": "openai-chat", "api_key_env": "GROQ_API_KEY"},
    {"id": "mistral", "label": "Mistral", "base_url": "https://api.mistral.ai/v1",
     "protocol": "openai-chat", "api_key_env": "MISTRAL_API_KEY"},
    {"id": "xai", "label": "xAI", "base_url": "https://api.x.ai/v1",
     "protocol": "openai-chat", "api_key_env": "XAI_API_KEY"},
    {"id": "together", "label": "Together AI", "base_url": "https://api.together.xyz/v1",
     "protocol": "openai-chat", "api_key_env": "TOGETHER_API_KEY"},
    {"id": "fireworks", "label": "Fireworks AI",
     "base_url": "https://api.fireworks.ai/inference/v1",
     "protocol": "openai-chat", "api_key_env": "FIREWORKS_API_KEY"},
    {"id": "cerebras", "label": "Cerebras", "base_url": "https://api.cerebras.ai/v1",
     "protocol": "openai-chat", "api_key_env": "CEREBRAS_API_KEY"},
    {"id": "deepinfra", "label": "DeepInfra",
     "base_url": "https://api.deepinfra.com/v1/openai",
     "protocol": "openai-chat", "api_key_env": "DEEPINFRA_API_KEY"},
    {"id": "nebius", "label": "Nebius", "base_url": "https://api.studio.nebius.ai/v1",
     "protocol": "openai-chat", "api_key_env": "NEBIUS_API_KEY"},
    {"id": "moonshot", "label": "Moonshot AI", "base_url": "https://api.moonshot.ai/v1",
     "protocol": "openai-chat", "api_key_env": "MOONSHOT_API_KEY"},
    {"id": "zai", "label": "Z.ai", "base_url": "https://api.z.ai/api/paas/v4",
     "protocol": "openai-chat", "api_key_env": "ZAI_API_KEY"},
    {"id": "alibaba", "label": "Alibaba DashScope",
     "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
     "protocol": "openai-chat", "api_key_env": "DASHSCOPE_API_KEY"},
    {"id": "minimax", "label": "MiniMax", "base_url": "https://api.minimax.chat/v1",
     "protocol": "openai-chat", "api_key_env": "MINIMAX_API_KEY"},
    {"id": "ollama", "label": "Ollama (local)", "base_url": "http://127.0.0.1:11434/v1",
     "protocol": "openai-chat", "api_key_env": "", "key_required": False,
     "local": True},
    # The local presets below are OpenAI-compatible servers the shipped images
    # run (Ollama, llama.cpp, vLLM); the discovery report
    # (`local_discovery.py`) names which one answered. A key is optional for all
    # of them, so `api_key_env` stays empty and `key_required=False`.
    {"id": "llamacpp", "label": "llama.cpp (local)",
     "base_url": "http://127.0.0.1:8081/v1", "protocol": "openai-chat",
     "api_key_env": "", "key_required": False, "local": True},
    {"id": "vllm", "label": "vLLM (local)",
     "base_url": "http://127.0.0.1:8000/v1", "protocol": "openai-chat",
     "api_key_env": "", "key_required": False, "local": True},
    {"id": "magnitude", "label": "Magnitude (local)",
     "base_url": "http://127.0.0.1:10100/inference/v1", "protocol": "openai-chat",
     "api_key_env": "", "key_required": False, "local": True},
    {"id": "strata", "label": "Strata (local)",
     "base_url": "http://127.0.0.1:8080/v1", "protocol": "openai-chat",
     "api_key_env": "", "key_required": False, "local": True},
]
CATALOG_BY_ID = {row["id"]: row for row in CATALOG}


def catalog_rows() -> List[Dict[str, Any]]:
    """A copy of the catalog; callers may decorate rows but not mutate the source."""
    return [dict(row) for row in CATALOG]


def catalog_entry(provider_id: str) -> Optional[Dict[str, Any]]:
    row = CATALOG_BY_ID.get(str(provider_id or "").strip().lower())
    return dict(row) if row else None
