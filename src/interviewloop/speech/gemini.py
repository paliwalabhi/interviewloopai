"""Speech to text and the voice on the Gemini Live API.

The code is in ``gemini_live`` (connection and messages), ``gemini_listen`` (speech to text) and
``gemini_voice``. Import from here.
"""

from interviewloop.speech.gemini_listen import GeminiSpeechToText, GeminiTranscription
from interviewloop.speech.gemini_live import (
    ENDPOINT,
    KEY_HEADER,
    Connect,
    Socket,
    SocketClosed,
    websocket_connect,
)
from interviewloop.speech.gemini_voice import GeminiVoice, overrun_limit_s, speak_frame

__all__ = [
    "ENDPOINT",
    "KEY_HEADER",
    "Connect",
    "GeminiSpeechToText",
    "GeminiTranscription",
    "GeminiVoice",
    "Socket",
    "SocketClosed",
    "overrun_limit_s",
    "speak_frame",
    "websocket_connect",
]
