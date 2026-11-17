# Design decisions (and the trade-offs behind them)

Short answers to the questions an interviewer is likely to ask about this project.

## Why run student code in the browser instead of on the server?
Executing untrusted code on the backend needs a real sandbox (gVisor/Firecracker, resource limits, no network).
Pyodide runs CPython compiled to WebAssembly inside a Web Worker: it is isolated by the browser, costs nothing on the
server, and the main thread kills the worker after 6 s to stop infinite loops. The trade-off is trust: a student can
fake a passing result. The server therefore re-checks what it can (expected test names, syntax via `ast`, forbidden
constructs). For graded exams you would add server-side grading in a sandbox.

## Why hybrid retrieval instead of only embeddings?
Beginner questions mix fuzzy intent ("how do I repeat something") with exact tokens (`ZeroDivisionError`, `append`).
Dense vectors handle the first, BM25 the second. Reciprocal Rank Fusion merges the two rankings without calibrating
scores. The eval suite has a case for each style; both retrieve the right document.

## Why pgvector and not a dedicated vector DB?
The corpus is small (~60 chunks) and already lives next to relational data (users, progress). One Postgres keeps
infrastructure simple and free (Neon). HNSW gives approximate search that stays fast if the corpus grows to
millions of chunks. The `Embedding` column type falls back to JSON on SQLite so local dev needs no setup.

## Why 768-dimension embeddings?
`gemini-embedding-001` outputs 3072 dims by default; 768 cuts storage and index size 4x with a small quality cost.
Reduced-dimension vectors must be re-normalised, which `normalize()` does, so cosine similarity equals the dot product.

## How do you make LLM output reliable enough to use as data?
1. Native JSON-schema decoding (Gemini `response_schema`) where available, JSON mode elsewhere.
2. Pydantic validation with semantic checks (4 distinct options, answer index in range).
3. One repair retry that feeds the validation error back to the model.
4. A deterministic fallback (static quiz, rule-based review) so the user flow never breaks.

## How do you know the tutor is any good?
`evals/run_evals.py` scores retrieval (hit-rate, MRR), required/forbidden keywords (incl. a prompt-injection case and
an off-topic case), citation use, latency, and LLM-as-judge ratings. Reports are saved per run so a prompt or model
change can be compared before shipping. Thumbs up/down in the UI collects real-world labels for the dataset.

## Why SSE and not WebSockets?
The stream is one-directional (server → browser) and per request. SSE works over plain HTTP, through Cloud Run and
proxies, with no connection state to manage. `fetch` + `ReadableStream` is used instead of `EventSource` because
the request is a POST with a JSON body and an auth header.

## Why a provider abstraction?
Free tiers change (model names, quotas). Isolating the vendor behind `LLMProvider` means swapping Gemini for Groq or
OpenAI is configuration, and tests/CI use a deterministic mock with no network or cost.

## How is the learner modelled?
Mastery = difficulty-weighted accuracy over the last 10 quiz answers for that topic (hard questions count double).
< 50% → easy questions and a "revise" recommendation; 50 to 80% → medium; > 80% → hard. Recency matters, so a student
who improves sees it immediately.

## Security notes
JWT (HS256) with bcrypt-hashed passwords; secrets from Secret Manager; non-root containers; CORS restricted to the
frontend origin; markdown rendered without raw HTML; lesson "whiteboard" markup parsed into React elements (no
`innerHTML`); prompts treat retrieved context and user code as data; per-user rate limits on LLM endpoints.
