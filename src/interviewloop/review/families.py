"""Which family a model belongs to, read from its name.

The provider does not say: one OpenAI-compatible endpoint serves models of many makers. Two models
of one family can share a blind spot, so the roles that check each other need different families.
"""

import re
from collections.abc import Sequence

from interviewloop.models.base import parse_spec

_FAMILIES = {
    "anthropic": r"claude",
    "google": r"gemini|gemma",
    "openai": r"gpt|^o\d",
    "meta": r"llama",
    "alibaba": r"qwen",
    "mistral": r"mistral|mixtral|codestral|magistral",
    "deepseek": r"deepseek",
    "moonshot": r"kimi",
    "zhipu": r"glm",
    "cohere": r"command",
    "xai": r"grok",
    "microsoft": r"phi-",
}


class FamilyError(ValueError):
    """The models may not check each other. The message says why."""


def family(spec: str) -> str:
    # The last path segment: "openai-compatible:acme/llama-4" is a llama, whoever hosts it.
    name = parse_spec(spec)[1].rsplit("/", 1)[-1].lower()
    found = [maker for maker, pattern in _FAMILIES.items() if re.search(pattern, name)]
    # A name that matches two, such as a distilled model, is as unknown as one that matches none.
    if len(found) != 1:
        raise FamilyError(f"cannot tell the model family of {spec} from its name")
    return found[0]


def require_different(specs: Sequence[str]) -> None:
    seen: dict[str, str] = {}
    for spec in specs:
        maker = family(spec)
        if maker in seen:
            raise FamilyError(
                f"{seen[maker]} and {spec} are both {maker} models. "
                "Name models of different families."
            )
        seen[maker] = spec
