# Task 10 v1: verified handbook scenarios

Source: `data/KB-A_Lumen-Institute-Student-Handbook.md` (SHA-256
`e8861b48642ee15430bf091fd6577bfc8d790146a3e7ad684cb6d53824858ae6`).
All 12 numbered sections were read. Markdown provides no page markers; `page: null`
means unavailable, not page zero. Each evidence excerpt is an exact source line.

`questions.json` records 13 source-verified question scenarios plus one missing
single-room-price scenario. The multi-section questions include every required
source excerpt, but `expected_anchor` is only one of them for compatibility
with `evaluate.py`. The follow-up and summary scenarios are source-verified,
not behavior-verified. `coverage.json` tracks conflicts and unspecified dates.
Section 11 overrides earlier rules; the library fine changes on 1 January 2027.
The exact day of the November amendment approval is not specified.

The earlier `task10-v1-20261205-minilm` JSON/CSV benchmark and isolated Qdrant
storage were generated on `data/sample.txt` with an earlier question list.
They remain untouched and must not be attributed to the Lumen handbook or
compared directly with these labels. No retrieval run, Gemini generation, or
answer-level verification was performed in this continuation.

The evaluator searches each question independently and scores a single anchor;
it does not test conversation history, full multi-section coverage, scholarship
calculation correctness, amendment precedence, or long-summary completeness.
The synthetic tests in `tests/test_task10_regression.py` remain diagnostics
of component behavior, not measured Lumen chat failures.

## Dense baseline on available public test corpus

The final run is `task10-v1-lumen-20261205-002`. It indexes only the two
files in `data/` (Lumen handbook and outdated Rô AI demo sample), with
MiniLM 384, recursive 700/100-character chunks, raw Top-5, and min_score 0.5.
The model ran offline. `retrieval_questions.json` contains 11 independently
answerable QA queries with all relevant chunk IDs labeled from exact evidence,
plus one absent-price query. Conversation-only and summary-only cases remain
in `questions.json` but are excluded from these single-query metrics.

Raw Recall@5 = 0.863636, Precision@5 = 0.327273, MRR = 0.753030,
nDCG@5 = 0.700547, Hit@5 = 1.0. There are 18 corpus chunks, 10 from the
handbook and 8 from the sample. The stage diagnostic recorded 21/25 source
excerpts in raw Top-5, 8/25 after the configured threshold and 8/25 in the
1200-word context. Only 1/11 QA queries retained every required excerpt in
context. The single-room pricing question was threshold-ACCEPTED (top score
about 0.55) despite missing price evidence. This is not an answer-level result.

Results: `results/embedding_evaluation_task10-v1-lumen-20261205-002.json`,
matching CSV, and `results/task10_v1_lumen_20261205_002_coverage.json`.
The earlier `-001` exploratory run is preserved, not overwritten.
The stage report reconstructs chunks from the unchanged source and scores;
it must only be used while source and chunking settings match the run.

No second authorized educational-policy document, symbolic-formula source,
or genuinely long source is available. The private account originals are
excluded. No Gemini generation, claim verification, or production scoped
search was run by this benchmark; scoped behavior is covered by mock/local tests.
