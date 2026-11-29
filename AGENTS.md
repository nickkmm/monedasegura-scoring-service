# AGENTS.md — monedasegura-scoring-service

Instructions for any coding agent (Claude Code, Antigravity, others) working in this repo.

## What this repo is
The **scoring-service** of MonedaSegura (Python 3.12, FastAPI, LightGBM): it returns the fraud probability of one transaction (`POST /score`), trains candidate models on labeled rows (`POST /retrain`), stores model files and serves the version the decision-service tells it to (`PUT /active-model`). It also owns the **seed job** that downloads the Sparkov dataset, colombianizes it and loads it into Postgres.

Owners: Nicholas, Laura (supervised by Nicolás). Status: MVP. `POST /score`, `POST /retrain`, `GET /models/{version}`, `PUT/GET /active-model`, `GET /health` and the seed job are implemented.

## Read first (shared context)
The shared specification lives in the sibling repo `../monedasegura-infra/docs/`. Read it; never copy it here.

| File | Why |
|---|---|
| `CONTEXT.md`, `MVP_PLAN.md` | the challenge and the MVP scope |
| `api/scoring-api.yaml` | **the contract this service implements** |
| `features.md` | the exact feature vector (names, types, defaults) the model consumes |
| `data.md` | the Sparkov dataset, its limitations and the colombianization the seed job must do |
| `model.md` | the tables the seed job writes into, and the retraining quality gate (§8) |

If the code and those documents disagree, the documents win: change them first with a PR against `monedasegura-infra`, then the code.

**If `../monedasegura-infra` does not exist, stop and set up the workspace before doing anything else** — never guess a contract, a feature name or a table:

```bash
# from the folder that contains this repo
git clone https://github.com/nickkmm/monedasegura-infra.git
sh monedasegura-infra/scripts/bootstrap-workspace.sh
```

The repos are not linked through git; they only rely on being sibling folders inside one workspace folder (e.g. `SecureMoney/`).

## Language policy
- **Everything is in English**: code, identifiers, comments, logs, error messages, docs, notebooks, commit messages, PR titles and descriptions.
- The only Spanish in the system is user-facing text in the Flutter app.

## Rules for this repo
- Implement the contract exactly: paths, status codes, field names and RFC 9457 errors.
- **Never use `scenario` or `source` as features.** `scenario` is the answer: it is only a label.
- The feature vector is exactly `Features` in `scoring-api.yaml` / `docs/features.md`; adding a feature is a PR against `monedasegura-infra` first.
- `/score` is on the critical path: keep the model loaded in memory; target p99 under 50 ms; return `503` when no model is loaded so the decision-service degrades to rules.
- `/retrain` never activates a model; the decision-service decides after its quality gate.
- Measure with PR-AUC, precision and recall — never accuracy (fraud is ~0.5 % of rows).
- Use a fixed random seed for sampling and training so results are reproducible.
- The dataset is never committed (no CSVs, Parquet or model files in git). Model files live only in the `models` bucket (S3 API); `/score` serves from memory; downloads in `/data`.
- Every request must carry `X-Service-Token` (except `/health`); the token comes from the environment.
- Do not modify the other repos from here.

### Code layout
- `app/main.py`: the FastAPI `app`, its `ModelRegistry` on `app.state.registry`, `GET /health` (`health`) and the `protected` router that requires `X-Service-Token`.
- `app/config.py`: `Settings` read from the environment (`SCORING_SERVICE_TOKEN`, `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`; defaults in the README's Configuration table), and the cached `get_settings()`.
- `app/problems.py`: `ProblemError`, `problem_response()` and the handlers that turn every error into RFC 9457 `application/problem+json`.
- `app/auth.py`: `require_service_token`, the `X-Service-Token` check (fails closed when no token is configured).
- `app/schemas.py`: the Pydantic models of `scoring-api.yaml` (`Features`, `ScoreRequest`, `RetrainRequest`, `Health`...).
- `app/features.py`: the feature names, categories, `default_features()` (the `features.md` defaults, used for the warm-up prediction) and `to_frame()`, which turns `Features` into the model's DataFrame.
- `app/storage.py`: `ModelStore`, which writes immutable `{version}/model.txt` and `{version}/metadata.json` in the `models` bucket and reads them back; the `StorageError` exceptions (`VersionExistsError`, `ArtifactNotFoundError`, `ModelNotFoundError`); and `get_store()`, the cached store endpoints use with `Depends(get_store)`.
- `app/seed/`: the seed job (`data.md`). `download.py`: `ensure_dataset` (Sparkov CSVs from Kaggle into the data dir, reused afterwards) and `DatasetUnavailableError`; `geo.py`: `COLOMBIAN_CITIES` and the spherical helpers (`haversine_km`, `initial_bearing_deg`, `destination_point`); `names.py`: fictitious Colombian names; `transform.py`: `read_sparkov`, `colombianize` (seeded sample into `customer`/`transaction` frames), `SeedData` and `SEED_NAMESPACE`; `load.py`: `load` (COPY into temp tables, then `INSERT ... ON CONFLICT DO NOTHING` in one transaction), `LoadResult` and `SchemaMissingError`; `__main__.py`: `main()`, which reads the seed env vars (`DATABASE_URL`, `SEED_CUSTOMERS`, `SEED_MONTHS`, `SEED_RANDOM_SEED`, `USD_TO_COP`, `SEED_DATA_DIR`, `KAGGLE_USERNAME`, `KAGGLE_KEY`; defaults in the README's Seed job table) and runs download, transform and load (exit codes 0, 2, 3).
- `app/serving.py`: `LoadedModel` and `ModelRegistry`, the in-memory model being served. `ModelRegistry.activate()` fetches the file, checks its SHA-256, parses it, checks its feature names against `FEATURE_NAMES` and runs a warm-up prediction before swapping it in under a lock; any failure is a `ProblemError` and keeps the current model. `get_registry()` returns the registry on `app.state.registry`.
- `app/routes/active_model.py`: `PUT /active-model` (`setActiveModel`) and `GET /active-model` (`getActiveModel`).
- `app/routes/models.py`: `POST /retrain` (`retrainModel`), which trains and stores a candidate without activating it, and `GET /models/{version}` (`getModel`).
- `app/routes/score.py`: `POST /score` (`scoreTransaction`), the fraud probability from the model in memory (503 when none is loaded).
- `app/training.py`: `train()`, `TrainingResult` and `InsufficientDataError`, the pure LightGBM training that returns contract `Metrics` (PR-AUC, ROC-AUC, precision, recall, gain-share feature importance).
- `tests/factories.py`: `make_features` and `make_training_rows`, the shared test factories (valid `Features` and deterministic labeled rows).
- `scripts/bench_score.py`: the manual, stdlib-only `/score` latency benchmark (p50/p95/p99); see the README's Benchmark section. Not run in CI.

Every new route except `/health` lives in a module under `app/routes/` with its own `APIRouter`, which `app/main.py` attaches to the `protected` router (above its `app.include_router(protected)` line) so it requires `X-Service-Token`; routes raise errors through `ProblemError`.

## Commands
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check .   # lint and format
pytest                                   # tests
uvicorn app.main:app --reload --port 8000
docker build -t monedasegura/scoring-service:dev .
docker run --rm monedasegura/scoring-service:dev seed   # seed job entry point
```
The image's entry point accepts `serve` (default) and `seed`, as expected by `../monedasegura-infra/docker-compose.yml`.

## Branches and commits
- Never push to `develop` or `main`. Create `feature/<task>`, `fix/<task>` or `docs/<task>` and open a PR against `develop`.
- `develop → main` is opened and merged only by Nicolás.
- CI (`.github/workflows/ci.yml`) must pass before merging.
- One topic per PR; commit messages in English, imperative mood.

## Skills
Repo-specific skills go in `.agents/skills/<name>/SKILL.md` (`.claude/skills` is a symlink to it), so they stay versioned with the code.

<!-- factory:start (managed by monedasegura-infra factory/bin/install; edit it there) -->
## Software factory

`/factory run` builds every open GitHub issue labeled `factory` **and assigned to you** through intake → spec → build → gate → review → approve, one PR per issue. A person always reviews and merges the PR: the factory never merges. State is in `factory/jobs/` (gitignored, local to your machine); `factory/bin/job` is its only writer. Checks: `factory/checks.sh`. Dashboard: `cd factory && python3 -m http.server`, then open http://localhost:8000/dashboard.html.

| Command | What it does |
|---|---|
| `/factory run` | release the issues whose dependencies are merged, then build your queue (3 at a time) |
| `/factory run <n>` | build issue `<n>` now (it must be assigned to you) |
| `/factory divide <#n, file or text>` | split a large request into PR-sized issues, each with an owner; shows the plan before creating anything |
| `/factory <anything>` | ask about jobs, give feedback on a PR waiting for you, or file a new feature |

- **Who builds what.** Every factory issue is assigned to one person, and each person's factory only takes their own issues, so two people never build the same issue. Never take an issue assigned to someone else.
- **Order.** A task that needs another one says `Depends on #n` and stays unlabeled; `/factory run` labels it once `#n` is closed by a merged PR.
- **Record.** Each PR carries the job's record (intake, spec, build, reviews, checks, decision) in `docs/factory-history/issue-<n>/`. Only the factory writes there.
- **Branches.** The factory pushes `factory/<job-id>` branches and opens PRs against `develop`; this is the only exception to the branch-name rule above.
- **Worktrees.** Each job works in its own git worktree, a full checkout of the repo at `.worktrees/<job-id>` (gitignored). A tool run from the repo root that doesn't read `.gitignore` sees those copies too; exclude `.worktrees/` in its config. **Sibling repos are relative to the main checkout, not to the worktree**: from a worktree, the shared docs are at `<main checkout>/../monedasegura-infra/docs/`.
- **Antigravity.** Use the App or the CLI (custom subagents aren't in the IDE yet), from the repo root: `agy --model <id>`, with an id from `agy models` (Gemini 4 Argon if your plan has it, otherwise Gemini 3.8 Flash), then the same `/factory` commands. The agents in `.agents/agents/` are generated from `.claude/agents/` by `factory/bin/sync-agents`; edit the `.claude/agents/` file and run it, never edit `.agents/agents/` by hand.
- **License.** The factory comes from ZazenCodes' software factory v2 (GPLv3, see `factory/LICENSE`).

### This repo (monedasegura-scoring-service)

- **Team.** Laura (`@LauCZ41`) and Nicholas (`@NSP2007`) build this repo; the planner assigns each task to one of them. Nicolás (`@nickkmm`) supervises, runs `/factory divide` and reviews.
- **Contract.** `../monedasegura-infra/docs/api/scoring-api.yaml` is what this service implements; `features.md` is the exact feature vector and `data.md` the seed job. Issues quote the sections they need, but the docs win if they disagree.
- **Tests.** Every task adds tests for its acceptance criteria and keeps `ruff` and `pytest` green. Tests never download the Sparkov dataset or need Postgres or the object store running: they use small fixtures and fakes. The gate uses a `.venv/` inside the worktree.
<!-- factory:end -->
