"""OpenAI itself: the compatible adapter with OpenAI's base URL."""

from interviewloop.models.openai_compatible import OpenAICompatibleProvider


class OpenAIProvider(OpenAICompatibleProvider):
    provider = "openai"
    default_base_url = "https://api.openai.com/v1"
