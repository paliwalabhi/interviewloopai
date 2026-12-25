"""The one place environment variables are read."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from interviewloop.content_format.models import InterviewType
from interviewloop.content_format.round_types import ROUND_TYPES
from interviewloop.models.base import MissingKeyError, parse_spec
from interviewloop.session.hints import HintTiming

NO_FALLBACK = "none"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        env_ignore_empty=True,
        # An error must never repeat what was loaded: it holds the keys.
        hide_input_in_errors=True,
    )

    anthropic_api_key: SecretStr | None = Field(None, validation_alias="ANTHROPIC_API_KEY")
    gemini_api_key: SecretStr | None = Field(None, validation_alias="GEMINI_API_KEY")
    openai_api_key: SecretStr | None = Field(None, validation_alias="OPENAI_API_KEY")
    # Empty means a `groq:` model uses the OpenAI-compatible key and address.
    groq_api_key: SecretStr | None = Field(None, validation_alias="GROQ_API_KEY")
    openai_compatible_base_url: str | None = Field(
        None, validation_alias="OPENAI_COMPATIBLE_BASE_URL"
    )
    openai_compatible_api_key: SecretStr | None = Field(
        None, validation_alias="OPENAI_COMPATIBLE_API_KEY"
    )

    db_path: Path = Field(Path("./interviewloop.db"), validation_alias="INTERVIEWLOOP_DB_PATH")
    spend_db_path: Path = Field(
        Path("./interviewloop-spend.db"), validation_alias="INTERVIEWLOOP_SPEND_DB_PATH"
    )
    spend_cap_usd: float = Field(30.0, ge=0, validation_alias="INTERVIEWLOOP_SPEND_CAP_USD")

    interviewer_model: str = Field(
        "gemini:gemini-3.1-flash-lite", validation_alias="INTERVIEWLOOP_INTERVIEWER_MODEL"
    )
    evaluator_model: str = Field(
        "anthropic:claude-haiku-5-5", validation_alias="INTERVIEWLOOP_EVALUATOR_MODEL"
    )
    # Used only when the first model is out of quota. "none" turns it off.
    fallback_model: str = Field(
        "anthropic:claude-haiku-5-5", validation_alias="INTERVIEWLOOP_FALLBACK_MODEL"
    )

    def key_for(self, provider: str) -> SecretStr:
        keys = {
            "gemini": self.gemini_api_key,
            "anthropic": self.anthropic_api_key,
            "openai": self.openai_api_key,
            "groq": self.groq_api_key or self.openai_compatible_api_key,
            "openai-compatible": self.openai_compatible_api_key,
        }
        if provider not in keys:
            raise MissingKeyError(f"unknown provider {provider!r}")
        key = keys[provider]
        if key is None:
            raise MissingKeyError(f"no API key is set for {provider}")
        return key

    def base_url_for(self, provider: str) -> str | None:
        """The address to use in place of the provider's own, or None for its own."""
        # A Groq key is only ever sent to Groq.
        if provider == "openai-compatible" or (provider == "groq" and self.groq_api_key is None):
            return self.openai_compatible_base_url
        return None

    @property
    def fallback_spec(self) -> str | None:
        return None if self.fallback_model.lower() == NO_FALLBACK else self.fallback_model

    @model_validator(mode="after")
    def _keys_for_chosen_models(self) -> "Settings":
        specs = [
            ("INTERVIEWLOOP_INTERVIEWER_MODEL", self.interviewer_model),
            ("INTERVIEWLOOP_EVALUATOR_MODEL", self.evaluator_model),
        ]
        if self.fallback_spec is not None:
            specs.append(("INTERVIEWLOOP_FALLBACK_MODEL", self.fallback_spec))
        for variable, spec in specs:
            try:
                provider = parse_spec(spec)[0]
            except ValueError as exc:
                raise ValueError(f"{variable}: {exc}") from None
            try:
                self.key_for(provider)
            except MissingKeyError as exc:
                raise ValueError(f"{exc} (needed by model {spec})") from None
        return self


class SpeechSettings(BaseSettings):
    """Speech to text and the voice. No key is needed until a spoken interview starts."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        env_ignore_empty=True,
        # An error must never repeat what was loaded: it holds the keys.
        hide_input_in_errors=True,
    )

    gemini_api_key: SecretStr | None = Field(None, validation_alias="GEMINI_API_KEY")
    speech_model: str = Field(
        "gemini:gemini-transcribe-live-1", validation_alias="INTERVIEWLOOP_SPEECH_MODEL"
    )
    voice_model: str = Field("gemini:gemini-3.8-live", validation_alias="INTERVIEWLOOP_VOICE_MODEL")
    # On a paid key, speech is charged and counted against the monthly cap.
    speech_paid: bool = Field(False, validation_alias="INTERVIEWLOOP_SPEECH_PAID")
    # The interviewer and the listener of a spoken interview, which must answer quickly.
    voice_interview_model: str = Field(
        "anthropic:claude-haiku-5-5", validation_alias="INTERVIEWLOOP_VOICE_INTERVIEW_MODEL"
    )
    # Pages allowed to open the voice socket besides the server's own, separated by commas.
    voice_origins_text: str = Field("", validation_alias="INTERVIEWLOOP_VOICE_ORIGINS")

    @property
    def voice_origins(self) -> tuple[str, ...]:
        return tuple(o.strip().rstrip("/") for o in self.voice_origins_text.split(",") if o.strip())


class StorageSettings(BaseSettings):
    """Where the session database is. It needs no model keys, so ``import`` works without them."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        env_ignore_empty=True,
        # An error must never repeat what was loaded: it holds the keys.
        hide_input_in_errors=True,
    )

    db_path: Path = Field(Path("./interviewloop.db"), validation_alias="INTERVIEWLOOP_DB_PATH")


ReplyMode = Literal["checked", "streamed"]


class InterviewSettings(BaseSettings):
    """How an interview behaves. It needs no model keys."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
        env_ignore_empty=True,
        # An error must never repeat what was loaded: it holds the keys.
        hide_input_in_errors=True,
    )

    reply_mode: ReplyMode = Field("checked", validation_alias="INTERVIEWLOOP_REPLY_MODE")
    stuck_minutes_coding: int = Field(
        3, ge=1, validation_alias="INTERVIEWLOOP_STUCK_MINUTES_CODING"
    )
    stuck_minutes_design: int = Field(
        3, ge=1, validation_alias="INTERVIEWLOOP_STUCK_MINUTES_DESIGN"
    )
    hint_offer_minutes_coding: int = Field(
        6, ge=0, validation_alias="INTERVIEWLOOP_HINT_OFFER_MINUTES_CODING"
    )
    hint_offer_minutes_design: int = Field(
        6, ge=0, validation_alias="INTERVIEWLOOP_HINT_OFFER_MINUTES_DESIGN"
    )
    stuck_minutes_case: int = Field(3, ge=1, validation_alias="INTERVIEWLOOP_STUCK_MINUTES_CASE")
    hint_offer_minutes_case: int = Field(
        6, ge=0, validation_alias="INTERVIEWLOOP_HINT_OFFER_MINUTES_CASE"
    )
    stuck_minutes_behavioural: int = Field(
        3, ge=1, validation_alias="INTERVIEWLOOP_STUCK_MINUTES_BEHAVIOURAL"
    )
    hint_offer_minutes_behavioural: int = Field(
        6, ge=0, validation_alias="INTERVIEWLOOP_HINT_OFFER_MINUTES_BEHAVIOURAL"
    )

    stuck_minutes_sql: int = Field(3, ge=1, validation_alias="INTERVIEWLOOP_STUCK_MINUTES_SQL")
    hint_offer_minutes_sql: int = Field(
        6, ge=0, validation_alias="INTERVIEWLOOP_HINT_OFFER_MINUTES_SQL"
    )

    def hint_timing(self, interview_type: InterviewType) -> HintTiming:
        """Each round type has a `stuck_minutes_<id>` and a `hint_offer_minutes_<id>` setting."""
        stuck: int = getattr(self, f"stuck_minutes_{interview_type}")
        offer: int = getattr(self, f"hint_offer_minutes_{interview_type}")
        return HintTiming(stuck_after_ms=stuck * 60_000, offer_after_ms=offer * 60_000)

    def hint_timings(self) -> dict[InterviewType, HintTiming]:
        return {type_id: self.hint_timing(type_id) for type_id in ROUND_TYPES}
