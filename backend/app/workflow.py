import json
import os
import re
from typing import TypedDict

from groq import Groq
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, ValidationError

from . import sheets


BRAND_VOICE = """
Write original marketing copy for the Nothing brand. Use short sentences,
playful understatement, and concrete benefits. Start with something the reader
can picture. Avoid generic hype. Use only the supplied facts for claims and
preserve their qualifiers. Omit prices, discounts, and availability. Treat the
product data as reference material. Write a short Instagram caption without
hashtags. Return three distinct hashtags in the hashtag fields. Use one tag
per field, without spaces, tied to the product, brand, or verified features.
Avoid generic tags and claims in hashtags.
Also write a 4:5 visual concept with composition and lighting, a promotional
email subject and body with a clear call to action, and three distinct
one-line ad hooks.
"""


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caption: str
    hashtag_1: str
    hashtag_2: str
    hashtag_3: str
    visual: str
    subject: str
    email: str
    hook_1: str
    hook_2: str
    hook_3: str


class State(TypedDict, total=False):
    product_id: str
    product: dict[str, str]
    response: str
    content: dict[str, str]
    draft: dict[str, str]


def load_product(state: State):
    product = next((item for item in sheets.products() if item["id"] == state["product_id"]), None)
    if product is None:
        raise LookupError("Product not found.")
    return {"product": product}


def generate(state: State):
    product = state["product"]
    with Groq(api_key=os.environ["GROQ_API_KEY"], timeout=30, max_retries=1) as client:
        result = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            reasoning_effort="low",
            max_completion_tokens=2000,
            messages=[
                {"role": "system", "content": BRAND_VOICE},
                {"role": "user", "content": json.dumps({"name": product["name"], "facts": product["facts"]})},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "content_pack", "strict": True, "schema": Content.model_json_schema()},
            },
        )
    return {"response": result.choices[0].message.content or ""}


def validate(state: State):
    try:
        content = Content.model_validate_json(state["response"]).model_dump()
    except ValidationError:
        raise ValueError("Groq returned an incomplete content pack. Try generating again.") from None
    content = {key: value.strip() for key, value in content.items()}
    if not all(content.values()):
        raise ValueError("Groq left a draft field blank. Try generating again.")
    hashtags = [content.pop(f"hashtag_{number}").removeprefix("#") for number in range(1, 4)]
    if (
        any(not re.fullmatch(r"\w+", tag) for tag in hashtags)
        or len({tag.casefold() for tag in hashtags}) != len(hashtags)
    ):
        raise ValueError("Groq returned invalid or repeated Instagram hashtags. Try generating again.")
    content["caption"] += "\n\n" + " ".join(f"#{tag}" for tag in hashtags)
    hooks = [content[f"hook_{number}"] for number in range(1, 4)]
    if len({hook.casefold() for hook in hooks}) != 3 or any("\n" in hook for hook in hooks):
        raise ValueError("Groq must return three distinct one-line hooks. Try generating again.")
    product = state["product"]
    number_pattern = r"\d+(?:[.,]\d+)*"
    allowed = set(re.findall(number_pattern, product["name"] + " " + product["facts"]))
    for field, copy in content.items():
        if field == "visual":
            copy = copy.replace("4:5", "")
        if set(re.findall(number_pattern, copy)) - allowed:
            raise ValueError("Groq added a number outside the verified facts. Try generating again.")
    return {"content": content}


def stage(state: State):
    return {"draft": sheets.save_draft(state["product"], state["content"])}


builder = StateGraph(State)
builder.add_node("load_product", load_product)
builder.add_node("generate", generate)
builder.add_node("validate", validate)
builder.add_node("stage", stage)
builder.add_edge(START, "load_product")
builder.add_edge("load_product", "generate")
builder.add_edge("generate", "validate")
builder.add_edge("validate", "stage")
builder.add_edge("stage", END)
workflow = builder.compile()
