"""Check an answer file against the request it answers; prints `valid` or the problem.

    python -m sealed.check_answer REQUEST_FILE

The answer is the file of the same name under the sibling `answers/` folder. Only the form is
checked (it parses, it fits the schema, it calls tools that exist); never the content.
"""

import argparse
import json
import sys
from pathlib import Path

import agentops.evals.judge as judge_models
import agentops.state as state_models


def problem(request: dict, text: str) -> str | None:
    if request.get("kind") == "tool_turn":
        try:
            reply = json.loads(text)
        except json.JSONDecodeError as error:
            return f"not JSON: {error}"
        if not isinstance(reply, dict) or set(reply) - {"content", "tool_calls"}:
            return 'the reply must be an object with only "content" and "tool_calls"'
        names = {t["function"]["name"] for t in request["tools"]}
        calls = reply.get("tool_calls") or []
        if not isinstance(calls, list):
            return "tool_calls must be a list"
        for call in calls:
            if not isinstance(call, dict) or call.get("name") not in names:
                return f"unknown tool call {call!r}; tools are {sorted(names)}"
            if not isinstance(call.get("args", {}), dict):
                return "args must be an object"
        if not calls and not str(reply.get("content", "")).strip():
            return "a turn with no tool call needs content"
        return None
    name = request["schema_name"]
    schema = getattr(state_models, name, None) or getattr(judge_models, name)
    try:
        schema.model_validate_json(text)
    except Exception as error:  # report any parse or validation failure as text
        return str(error)[:1500]
    return None


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("request")
    a = p.parse_args()
    request_path = Path(a.request)
    answer_path = request_path.parent.parent / "answers" / request_path.name
    if not answer_path.exists():
        print(f"missing answer file {answer_path}")
        sys.exit(1)
    found = problem(json.loads(request_path.read_text()), answer_path.read_text())
    if found:
        print(found)
        sys.exit(1)
    print("valid")


if __name__ == "__main__":
    main()
