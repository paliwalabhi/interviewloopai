"""Build the speech to text and the voice from settings, each behind the shared spending cap."""

from interviewloop.models.base import MissingKeyError, parse_spec
from interviewloop.models.spend import PriceTable, SpendGuard
from interviewloop.settings import SpeechSettings
from interviewloop.speech.base import SpeechToText, Voice
from interviewloop.speech.gemini import GeminiSpeechToText, GeminiVoice
from interviewloop.speech.meter import SpeechMeter, speech_price


def _gemini_model(spec: str) -> str:
    provider, model = parse_spec(spec)
    if provider != "gemini":
        raise MissingKeyError(f"unknown speech provider {provider!r}")
    return model


def build_speech(
    settings: SpeechSettings, guard: SpendGuard, prices: PriceTable | None = None
) -> tuple[SpeechToText, Voice]:
    """The two speech parts. A missing key or an unpriced model is an error before any call."""
    table = prices or PriceTable.load()
    if settings.gemini_api_key is None:
        raise MissingKeyError("no API key is set for gemini, which speech needs")
    listen = _gemini_model(settings.speech_model)
    speak = _gemini_model(settings.voice_model)
    paid = settings.speech_paid
    return (
        GeminiSpeechToText(
            listen,
            settings.gemini_api_key,
            meter=SpeechMeter(
                guard,
                settings.speech_model,
                speech_price(table, settings.speech_model, paid=paid),
            ),
        ),
        GeminiVoice(
            speak,
            settings.gemini_api_key,
            meter=SpeechMeter(
                guard, settings.voice_model, speech_price(table, settings.voice_model, paid=paid)
            ),
        ),
    )
