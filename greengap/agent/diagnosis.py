"""The answer the model must give. Extra fields, such as a self-rated confidence, are ignored."""

import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

Ids = Annotated[
    list[str], BeforeValidator(lambda v: [v] if isinstance(v, str) else [] if v is None else v), Field(max_length=30)
]
Text = Annotated[str, Field(min_length=1, max_length=1500)]
Name = Annotated[str, Field(min_length=1, max_length=200)]


class Hypothesis(BaseModel):
    id: Name
    statement: Text
    status: Literal["confirmed", "rejected", "open"]
    evidence_for: Ids = []
    evidence_against: Ids = []


class Event(BaseModel):
    ts: Name
    event: Text
    evidence: Ids = []


class Link(BaseModel):
    from_: Annotated[str, Field(alias="from", min_length=1, max_length=500)]
    to: Annotated[str, Field(min_length=1, max_length=500)]
    evidence: Ids = []
    model_config = {"populate_by_name": True}


class RootCause(BaseModel):
    component: Name
    change_id: str | None = None
    mechanism: Text
    evidence: Ids = []


class Symptom(BaseModel):
    text: Text
    evidence: Ids = []


class Diagnosis(BaseModel):
    hypotheses: Annotated[list[Hypothesis], Field(min_length=1, max_length=12)]
    root_cause: RootCause | None = None
    causal_chain: Annotated[list[Link], Field(max_length=12)] = []
    timeline: Annotated[list[Event], Field(max_length=25)] = []
    symptoms: Annotated[list[Symptom], Field(max_length=12)] = []

    @property
    def confirmed(self):
        return [h for h in self.hypotheses if h.status == "confirmed"]


def parse(text):
    """Find the JSON object in a reply and validate it. Raises ValueError with a message for the model."""
    text = re.sub(r"(?s)<think>.*?</think>", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("the reply holds no JSON object")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except RecursionError:
        raise ValueError("the JSON is nested too deeply") from None
    return Diagnosis.model_validate(data)


def schema():
    """JSON schema without $ref, which some providers do not accept."""
    full = Diagnosis.model_json_schema()
    definitions = full.pop("$defs", {})

    def expand(node):
        if isinstance(node, list):
            return [expand(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return expand(definitions[node["$ref"].rsplit("/", 1)[-1]])
        return {
            k: expand(v)
            for k, v in node.items()
            if k not in ("title", "default", "description", "maxLength", "minLength")
            or (k == "title" and isinstance(v, dict))
        }

    result = expand(full)
    result["required"] = list(result["properties"])
    return result
