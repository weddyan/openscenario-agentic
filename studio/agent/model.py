# SPDX-License-Identifier: MPL-2.0

"""One chat interface for Ollama and OpenAI-compatible deployments."""

import json
import os

import httpx
from pydantic import BaseModel, Field

from studio.settings import BASE_URL, MODEL, MODEL_TIMEOUT


class XmlPair(BaseModel, extra="forbid"):
    """Complete standalone OpenSCENARIO and OpenDRIVE document pair."""

    xosc: str = Field(min_length=1)
    xodr: str = Field(min_length=1)


class Grade(BaseModel, extra="forbid"):
    """Model assessment of how well a recorded run matches its request."""

    score: int = Field(ge=0, le=100)
    explanation: str = Field(min_length=1)


def ask(instruction, payload, output, *, on_messages=None):
    """Request structured model output from an OpenAI-compatible endpoint."""
    messages = [
        {
            "role": "system",
            "content": instruction
            + " Respond with a JSON object following this schema: "
            + json.dumps(output.model_json_schema()),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]
    token = os.getenv("STUDIO_API_KEY")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if on_messages is not None:
        on_messages(messages)
    response = httpx.post(
        BASE_URL + "/chat/completions",
        headers=headers,
        timeout=httpx.Timeout(MODEL_TIMEOUT, connect=min(10, MODEL_TIMEOUT)),
        json={
            "model": MODEL,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 8192
            if output is XmlPair
            else 2048
            if output.__name__ in {"Scene", "JunctionPlan"}
            else 512,
            "response_format": (
                {"type": "json_object"}
                if os.getenv("STUDIO_JSON_MODE") == "object"
                else {
                    "type": "json_schema",
                    "json_schema": {
                        "name": output.__name__,
                        "schema": output.model_json_schema(),
                    },
                }
            ),
        },
    )
    response.raise_for_status()
    return output.model_validate_json(
        response.json()["choices"][0]["message"]["content"]
    )
