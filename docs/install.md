# Install InterviewLoop on your own machine

These steps take a new Linux or macOS machine from a fresh clone to a spoken interview in Chrome or Edge. Windows is not supported. Everything runs on your machine: your keys stay in a file there, the server listens only on `127.0.0.1`, and nothing is uploaded except the model calls themselves.

## What you need

- Git.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs a suitable Python (3.11 or later).
- Node 26 with npm, the version in `.nvmrc`. Any way of installing it works, such as [nvm](https://github.com/nvm-sh/nvm) (`nvm install` in the project folder) or the installer from [nodejs.org](https://nodejs.org/).
- Chrome or Edge, and headphones for spoken interviews.
- A Gemini API key, and an Anthropic API key for spoken interviews. The next section says how to get them and what they cost.

## Steps

```sh
git clone https://github.com/paliwalabhi/interviewloopai.git
cd interviewloopai
uv sync
npm --prefix web ci
npm --prefix web run build
cp .env.example .env
```

`npm --prefix web ci` also fetches the Pyodide packages some problems use, DuckDB and pandas with what pandas needs, from Pyodide's release files, and checks each against the hash in Pyodide's own list. It stops with the file's name if one does not match.

Open `.env` in a text editor and fill in `GEMINI_API_KEY` and `ANTHROPIC_API_KEY`. Leave the other lines as they are. Never commit `.env` or send it to anyone.

Then check the setup:

```sh
uv run interviewloop doctor
```

It names each key that is missing or that its provider refused, and what needs it, and says whether the web app is built. It asks each provider for its list of models, which costs nothing, and never prints a key. When it says "Ready", start the server:

```sh
uv run interviewloop serve
```

Open http://127.0.0.1:8000 in Chrome or Edge. Pick a problem and press "Spoken interview" for a spoken one, or Start for a typed one. The first time, the browser asks to use the microphone. `serve` also says on start whether spoken interviews are on, and why not if they are off.

To stop the server, press Ctrl+C in its terminal. Your interviews stay in `interviewloop.db` in the project folder.

## Keys and what they cost

Prices and free limits were checked on 2026-12-18 (`docs/scope.md`). They change, so check the provider's own page before relying on them.

- **Gemini** (`GEMINI_API_KEY`): get one from the API keys page of [Google AI Studio](https://aistudio.google.com/apikey), signed in with a Google account. Use a key from a project without billing, so it stays on the free tier. The free tier runs typed interviews and speech. `gemini-3.1-flash-lite` allows about 15 requests a minute and 500 a day. Google does not publish free limits for its live speech models. In the European Economic Area, Switzerland and the United Kingdom, Google's terms require the paid service ([pricing](https://ai.google.dev/gemini-api/docs/pricing)).
- **Anthropic** (`ANTHROPIC_API_KEY`): get one from the API keys page of the [Claude Console](https://platform.claude.com/), which needs a payment method. Claude Haiku 5.5 scores the interviews you ask it to ("Evaluate now"), runs the interviewer of a spoken one, and takes over a typed one when the Gemini free quota runs out. It costs 0.10 US dollars per million input tokens and 0.50 per million output tokens ([pricing](https://platform.claude.com/docs/en/about-claude/pricing)), roughly 0.05 to 0.10 dollars an interview. There is no free tier.
- **The spending cap**: the server stops paid calls once the month's paid spend reaches `INTERVIEWLOOP_SPEND_CAP_USD`, 30 dollars unless you change it. `0` allows free tiers only.

Without an Anthropic key, set `INTERVIEWLOOP_FALLBACK_MODEL=none` and `INTERVIEWLOOP_EVALUATOR_MODEL=gemini:gemini-3.1-flash-lite` in `.env`: typed interviews then run on the Gemini free tier alone, and spoken interviews stay off. The free model has not passed the scoring checks, so read its scores with care.

## The free-tier notice

On Gemini's free tier, Google uses your prompts, responses and audio to improve its products, and people may read them or listen to them. Its terms say not to submit personal information. So do not say or type anything private in an interview on a free key. The app shows this notice again before each spoken interview. On the paid Anthropic path, interview text goes to Anthropic's API. This app stores no audio.

## Sending feedback

After an interview, the page has a feedback box. To send the owner everything at once, open "Your interviews" and press Export. It writes one file, `interviewloop-export.json`, with each interview's problem, levels, disputes and your feedback. What you said is in it only if you tick "Include what was said in each interview". It never holds a key. `uv run interviewloop export --out FILE` writes the same file.

## When something goes wrong

- **A spoken reply is cut off, or something else misbehaves**: send `interviewloop.log` from the project folder. It says why each line ended and holds no words of yours.
- **`doctor` says a key is refused**: copy it again in full, with no spaces or quotes, and check that it is still active on the provider's page.
- **`doctor` says it could not check a key**: the provider did not answer, often because the machine is offline. `uv run interviewloop doctor --offline` checks only that the keys are set.
- **The web app is not built**: run `npm --prefix web ci && npm --prefix web run build` again and look for the first error.
- **The interviewer hears itself**: use headphones. Speakers can feed its voice back into the microphone.
- **`uv sync` cannot find a Python**: run `uv python install`, then `uv sync` again.
