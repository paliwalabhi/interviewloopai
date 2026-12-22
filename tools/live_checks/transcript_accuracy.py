"""Exit check: how well speech to text heard fixtures/speech/script.txt read aloud.

    uv run python tools/live_checks/transcript_accuracy.py --session ID

Start a spoken design interview, read the whole script, press End, then run this. It calls no
model. It reads the candidate's spoken turns as they were heard, without corrections.
"""

import argparse
import re
import sys
from pathlib import Path

from interviewloop.events import EventStore, SessionId, Turn

FIXTURES = Path("fixtures/speech")
WORD_ERRORS_BAR = 0.10
TERMS_BAR = 0.9


def say(*parts: object) -> None:
    sys.stdout.write(" ".join(str(p) for p in parts) + "\n")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace(",", "").replace("-", " "))


def word_errors(reference: str, heard: str) -> int:
    """Words substituted, missed or added: the edit distance over words."""
    want, got = words(reference), words(heard)
    row = list(range(len(got) + 1))
    for i, w in enumerate(want, start=1):
        above, row[0] = row[0], i
        for j, g in enumerate(got, start=1):
            above, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, above + (w != g))
    return row[-1]


def terms_found(terms: list[str], heard: str) -> list[str]:
    text = f" {' '.join(words(heard))} "
    return [t for t in terms if f" {' '.join(words(t))}" in text]


def verdict(errors: int, words: int, found: int, terms: int) -> str:
    ok = errors <= WORD_ERRORS_BAR * words and found >= TERMS_BAR * terms
    return "PASS" if ok else "FAIL"


def main() -> None:
    parser = argparse.ArgumentParser(prog="transcript-accuracy")
    parser.add_argument("--db", type=Path, default=Path("interviewloop.db"))
    parser.add_argument("--session", required=True, help="the id, or its first characters")
    args = parser.parse_args()
    store = EventStore(args.db)
    found_ids = [s for s, _ in store.list_sessions(1000) if str(s).startswith(args.session)]
    if len(found_ids) != 1:
        raise SystemExit(f"{len(found_ids)} sessions match {args.session!r}")
    heard = " ".join(
        e.event.text
        for e in store.read(SessionId(found_ids[0]))
        if isinstance(e.event, Turn)
        and e.event.speaker == "candidate"
        and e.event.source == "speech"
        and e.event.corrects is None
    )
    script = (FIXTURES / "script.txt").read_text()
    terms = [t for t in (FIXTURES / "terms.txt").read_text().split("\n") if t]
    errors, total = word_errors(script, heard), len(words(script))
    got = terms_found(terms, heard)
    say("words in script:", total, "word errors:", errors, f"({errors / total:.1%})")
    say("terms heard:", len(got), "of", len(terms))
    say("terms missed:", [t for t in terms if t not in got])
    say("result:", verdict(errors, total, len(got), len(terms)))


if __name__ == "__main__":
    main()
