# Model layer

One interface, four adapters, one spend cap. Code is in `src/interviewloop/models/` and `src/interviewloop/settings.py`.

## Interface

```python
provider.stream_text(request)                 # async iterator of text chunks
await provider.complete_json(request, Schema) # Completion: value, usage, model, request_id
```

A model is named `provider:model`, for example `gemini:gemini-3.1-flash-lite`. Providers: `gemini`, `anthropic`, `openai`, `groq` and `openai-compatible`. `openai-compatible` uses `OPENAI_COMPATIBLE_BASE_URL` and `OPENAI_COMPATIBLE_API_KEY`. `groq` uses `GROQ_API_KEY`, which is sent only to Groq. When `GROQ_API_KEY` is empty, `groq` uses the two OpenAI-compatible settings instead. Provider SDKs are not used. Each adapter calls the HTTP API with `httpx`.

## Order of use

1. The model in `INTERVIEWLOOP_INTERVIEWER_MODEL` or `INTERVIEWLOOP_EVALUATOR_MODEL` answers. By default the interviewer is Gemini on the free tier and the evaluator is `anthropic:claude-haiku-5-5`, which is paid.
2. If it is out of quota, the call goes to `INTERVIEWLOOP_FALLBACK_MODEL` (default `anthropic:claude-haiku-5-5`). Out of quota means HTTP 429 after the retries, or a `Retry-After` over 60 seconds. Any other error, such as a 500 or a bad key, does not start a paid call. A stream falls back only if no text has arrived yet. Set the fallback to `none` to stay free only.
3. Every call to a paid model goes through the spend cap.

## Spend cap

- `prices.toml` lists the price of each model. A model missing from the file is refused.
- Before a paid call, `SpendGuard.reserve` writes its worst case (input estimated at 4 characters a token, plus `max_output_tokens`) into the ledger. If the month's total with it would pass `INTERVIEWLOOP_SPEND_CAP_USD`, nothing is written and it raises `SpendCapReached`. The check and the write are one SQLite transaction, so calls that overlap, in one process or several, cannot share the same room under the cap.
- When the provider reports the token counts, `Reservation.settle` replaces the worst case with the real cost. This includes a billed reply that fails to parse (`UnparsedReply`, a kind of `InvalidModelOutput`). A stream reports its own counts when it ends, through `on_usage`.
- Every other call keeps its worst case, because the provider may have billed it: one that is cancelled, stopped early, times out or fails, or whose reply has no text or no token counts. This includes a call refused with HTTP 401 or 429, so repeated failures on a paid model use up room under the cap.
- The worst case is an estimate. If a prompt has more tokens than estimated, the real cost is recorded and can be higher.
- Speech shares the cap. Its prices are in `prices.toml` too, free under `models` and paid under `paid_speech` (`docs/speech.md`).
- The ledger is its own SQLite file (`INTERVIEWLOOP_SPEND_DB_PATH`). The month is the UTC calendar month.
- Free models are never refused. Raising the cap needs the owner's approval.

## Errors

All derive from `ProviderError`. None holds a prompt, a response body or a key.

| Error | When | Retried |
|---|---|---|
| `ProviderTimeout` | No answer in 60 s (connect 10 s) | Yes |
| `ProviderRateLimited` | HTTP 429 | Yes, after `Retry-After` if it is 60 s or less |
| `ProviderServerError` | HTTP 5xx or a network error | Yes |
| `ProviderAuthError` | HTTP 401 or 403 | No |
| `ProviderRequestError` | Other 4xx | No |
| `InvalidModelOutput` | Not JSON, or does not fit the schema | No |
| `SpendCapReached`, `UnpricedModel` | The cap, or an unlisted model | No |

At most 3 attempts, with 1 s then 2 s of backoff and a little jitter.

## Provider notes

- **Keys** go in headers (`x-goog-api-key`, `x-api-key`, `Authorization`), never in a URL.
- **JSON.** Every adapter puts the schema in the system prompt and validates the reply itself. Gemini and the OpenAI-style adapters also ask for JSON mode. Gemini is also sent the schema as `responseJsonSchema`, so the server enforces it (checked live on 2026-12-19 with the evaluator's schema). Anthropic is sent it as `output_config.format`, with the keywords that mode rejects (`minimum`, `minLength` and the like) removed and `additionalProperties: false` added to every object, which it requires. We validate every reply anyway. A reply wrapped in a code fence is accepted, and text after the first JSON value is ignored.
- **Haiku 5.5** is sent no `temperature`, `top_p` or `top_k`, because it rejects them. `effort` goes in `output_config`. Its thinking tokens count toward `max_output_tokens`, so a small limit can leave no room for text (a limit of 100 returned an empty reply in the live check). Use 1,000 or more.
- **Gemini** thinking tokens are counted as output. A part marked `thought: true` is the model's reasoning and is never part of a reply.

## Settings

`Settings` is the only reader of environment variables. It fails at startup if a chosen model's provider has no key. Every variable is in [.env.example](../.env.example), and a test checks that the two lists match.

## Live check

`python -m interviewloop.models.live <provider:model>` makes one JSON call and one streamed call using keys from `.env`, and prints the tokens, latency and this month's spend.
