"""Claude 呼び出し（JSONスキーマで出力を固定）。"""
from __future__ import annotations

import json

import anthropic

import common  # noqa: F401  (.env を読む)

MODEL = "claude-opus-5-5"
_client = anthropic.Anthropic()


def ask_json(prompt: str, schema: dict, system: str = "", effort: str = "medium", max_tokens: int = 32000) -> dict:
    kwargs = dict(
        model=MODEL,
        max_tokens=max_tokens,
        betas=["server-side-fallback-2026-07-01"],
        extra_body={"fallbacks": "default"},  # SDK 0.106 には引数がないので body に直接入れる
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    if system:
        kwargs["system"] = system
    with _client.beta.messages.stream(**kwargs) as stream:
        msg = stream.get_final_message()
    u = msg.usage
    print(f"[usage] in={u.input_tokens} out={u.output_tokens}", file=__import__("sys").stderr)
    if msg.stop_reason == "refusal":
        raise RuntimeError("refusal")
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text)
