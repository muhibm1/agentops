"""`HandoffToolModel`: a tool-calling chat model whose turns are written outside this process.

The plain LangChain agent (`create_agent` with `HumanInTheLoopMiddleware`) needs a model that
calls tools, which the structured-only `live.handoff.HandoffChatModel` does not. This one keys
each turn by a hash of the whole conversation so far and the tools offered. If
`answers/<key>.json` exists it is the turn: `{"content": "...", "tool_calls": [{"name": ...,
"args": {...}}]}`; otherwise the turn is written to `requests/<key>.json` and `AnswerNeeded` is
raised. A run is replayed from its start each time, so earlier turns come from their answers.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel, LanguageModelInput
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from live.handoff import AnswerNeeded, text_of


def rendered(message: BaseMessage) -> dict[str, Any]:
    """One message as the answerer sees it: role, text, and any tool calls or tool call id."""
    out: dict[str, Any] = {"role": message.type, "text": text_of(message)}
    if isinstance(message, AIMessage) and message.tool_calls:
        out["tool_calls"] = [{"name": c["name"], "args": c["args"]} for c in message.tool_calls]
    name = getattr(message, "name", None)
    if message.type == "tool" and name:
        out["tool_name"] = name
    return out


class HandoffToolModel(BaseChatModel):
    folder: Path
    tools_spec: list[dict[str, Any]] = []
    model: str = "claude-opus-5-5 (separate session)"

    @property
    def _llm_type(self) -> str:
        return "handoff-tools"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        return self.model_copy(update={"tools_spec": [convert_to_openai_tool(t) for t in tools]})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        turn = {"tools": self.tools_spec, "messages": [rendered(m) for m in messages]}
        key = hashlib.sha256(json.dumps(turn, sort_keys=True).encode()).hexdigest()[:20]
        answer = self.folder / "answers" / f"{key}.json"
        if not answer.exists():
            request = self.folder / "requests" / f"{key}.json"
            request.parent.mkdir(parents=True, exist_ok=True)
            request.write_text(json.dumps({"key": key, "kind": "tool_turn", **turn}, indent=1))
            raise AnswerNeeded(key)
        text = answer.read_text()
        reply = json.loads(text)
        calls = [
            {"name": c["name"], "args": c.get("args", {}), "id": f"call_{key[:10]}_{i}"}
            for i, c in enumerate(reply.get("tool_calls") or [])
        ]
        chars_in = sum(len(m["text"]) for m in turn["messages"])
        message = AIMessage(
            content=reply.get("content", ""),
            tool_calls=calls,
            usage_metadata={
                "input_tokens": math.ceil(chars_in / 4),
                "output_tokens": math.ceil(len(text) / 4),
                "total_tokens": 0,
            },
            response_metadata={"model_name": self.model},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])
