VERDICT: PASS

## Summary
- Adds `app/routes/models.py` with `POST /retrain` and `GET /models/{version}`, and includes it on `protected` in `app/main.py`.
- The handler follows the spec steps in order: exists check (409), train (422 on insufficient data), metadata, put_model (409 on a race), then the response built from the stored metadata.
- It logs one INFO line, never touches the registry, and adds no new handlers.
- `tests/test_retrain.py` covers acceptance criteria 1 to 11 on moto, with a spy for the no-training-on-409 case.

## Findings
None.

## Notes
- AGENTS.md's "Code layout" lists `app/routes/active_model.py` but not the new `app/routes/models.py`. The spec put docs out of scope, so this is non-blocking, but a follow-up line would help.
- The success log reports the whole-handler duration, as the spec assumes.
