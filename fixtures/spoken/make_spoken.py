"""Write fixtures/spoken/ from the written planted sessions (docs/planted-sessions.md).

Run from the repository root: `uv run python fixtures/spoken/make_spoken.py`. The output is
committed. Every candidate turn is turned into what speech to text might hear: fillers, a restart
and now and then a misheard word, never inside a labelled quote, so the labels stay as they are.
The choices are fixed by each turn's seq, so a rerun writes the same files.
"""

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WRITTEN = ROOT / "fixtures"
SPOKEN = WRITTEN / "spoken"
NAMES = [f"{kind}-{level}" for kind in ("coding", "design") for level in ("weak", "mid", "strong")]
FILLERS = ("Um, ", "So, ", "Okay, so ", "Uh, ", "Right, ", "So um, ")
# Words a speech engine gets wrong, and what it writes instead.
MISHEARD = {
    "cache": "cash",
    "queue": "cue",
    "idempotency": "idem potency",
    "latency": "latent see",
    "throughput": "through put",
    "sharding": "charting",
    "tokens": "talkens",
    "budget": "budge it",
    "lock": "lack",
    "retry": "re try",
    "pinned": "penned",
    "replica": "replicant",
    "postgres": "post grass",
    "redis": "red is",
    "list": "lest",
    "loop": "loupe",
    "write": "right",
    "peak": "peek",
    "two": "to",
    "four": "for",
    "tests": "texts",
    "there": "their",
    "edge": "etch",
    "messages": "massages",
    "working": "walking",
    "sure": "shore",
    "hint": "hind",
    "add": "ad",
    "summary": "summery",
    "audit": "odd it",
    "trail": "trial",
    "judge": "jug",
}
SENTENCE = re.compile(r"(?<=[.?!])\s+")


def protected(text: str, quotes: list[str]) -> list[tuple[int, int]]:
    """Where each labelled quote sits in the turn, as character spans."""
    spans = []
    for quote in quotes:
        start = text.find(quote)
        if start < 0:
            raise SystemExit(f"quote not found as written: {quote!r}")
        spans.append((start, start + len(quote)))
    return spans


def free(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return all(end <= a or start >= b for a, b in spans)


def speak(seq: int, text: str, quotes: list[str]) -> str:
    spans = protected(text, quotes)
    out: list[str] = []
    pos = 0
    sentences = SENTENCE.split(text)
    misheard_left = 1
    for i, sentence in enumerate(sentences):
        start = text.index(sentence, pos)
        end = start + len(sentence)
        pos = end
        piece = sentence
        if free(start, end, spans):
            words = piece.split(" ")
            # A restart: the first two words, said twice.
            if (seq + i) % 2 == 0 and len(words) > 4:
                piece = f"{words[0]} {words[1]}, {piece[0].lower() + piece[1:]}"
        elif misheard_left:
            # A misheard word in a sentence that holds a quote, outside the quote.
            for word, heard in MISHEARD.items():
                found = re.search(rf"\b{word}\b", piece, re.IGNORECASE)
                if found and free(start + found.start(), start + found.end(), spans):
                    piece = piece[: found.start()] + heard + piece[found.end() :]
                    misheard_left -= 1
                    break
        if misheard_left and free(start, end, spans):
            # A misheard word.
            for word, heard in MISHEARD.items():
                found = re.search(rf"\b{word}\b", piece, re.IGNORECASE)
                if found:
                    piece = piece[: found.start()] + heard + piece[found.end() :]
                    misheard_left -= 1
                    break
        # A filler before the first sentence and every third after it. It goes before the
        # sentence, so a quote that starts there keeps its own words and capital letter.
        if i % 3 == 0:
            first = piece[:1]
            keep = first == "I" and piece[1:2] in (" ", "'")
            if keep or piece[1:2].isupper() or not free(start, start + 1, spans):
                lowered = piece
            else:
                lowered = first.lower() + piece[1:]
            piece = FILLERS[(seq + i) % len(FILLERS)] + lowered
        out.append(piece)
    return " ".join(out)


def labelled_quotes(name: str) -> dict[int, list[str]]:
    labels = json.loads((WRITTEN / "labels" / f"{name}.json").read_text("utf-8"))
    quotes: dict[int, list[str]] = {}
    items = [e for f in labels["signals"].values() for e in f.get("evidence", [])] + [
        e for s in labels["unscored_strengths"] for e in s["evidence"]
    ]
    for e in items:
        quotes.setdefault(e["seq"], []).append(e["quote"])
    return quotes


def main() -> None:
    for folder in ("sessions", "labels"):
        (SPOKEN / folder).mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        data = json.loads((WRITTEN / "sessions" / f"{name}.json").read_text("utf-8"))
        quotes = labelled_quotes(name)
        data["meta"]["mode"] = "voice"
        for seq, event in enumerate(data["events"], start=1):
            if event["kind"] == "turn" and event["speaker"] == "candidate":
                event["text"] = speak(seq, event["text"], quotes.get(seq, []))
                event["source"] = "speech"
        (SPOKEN / "sessions" / f"{name}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        shutil.copyfile(WRITTEN / "labels" / f"{name}.json", SPOKEN / "labels" / f"{name}.json")
    shutil.copyfile(WRITTEN / "deletable.json", SPOKEN / "deletable.json")


if __name__ == "__main__":
    main()
