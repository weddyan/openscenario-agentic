"""One chat interface for Ollama and OpenAI-compatible deployments."""

import json
import os

import httpx
from pydantic import BaseModel, Field

from studio.settings import BASE_URL, MODEL

from .highway import Highway


class Draft(BaseModel, extra="forbid"):
    highway: Highway | None = None
    xosc: str | None = None
    xodr: str | None = None


class XmlPair(BaseModel, extra="forbid"):
    xosc: str = Field(min_length=1)
    xodr: str = Field(min_length=1)


class Grade(BaseModel, extra="forbid"):
    score: int = Field(ge=0, le=100)
    explanation: str = Field(min_length=1)


def ask(instruction, payload, output):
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
    response = httpx.post(
        BASE_URL + "/chat/completions",
        headers=headers,
        timeout=180,
        json={
            "model": MODEL,
            "messages": messages,
            "temperature": 0,
            "max_tokens": 8192 if output is XmlPair else 512,
            "response_format": (
                {"type": "json_object"}
                if os.getenv("STUDIO_JSON_MODE") == "object"
                else {
                    "type": "json_schema",
                    "json_schema": {"name": output.__name__, "schema": output.model_json_schema()},
                }
            ),
        },
    )
    response.raise_for_status()
    return output.model_validate_json(response.json()["choices"][0]["message"]["content"])
