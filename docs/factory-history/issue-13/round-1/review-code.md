VERDICT: PASS

## Summary
- `app/seed.py` became the `app/seed/` package with `download.py`, `geo.py`, `names.py`, `transform.py` and a `__main__.py` stub that behaves as before.
- `pyproject.toml` adds `app.seed` to the packages and pins `tzdata==2026.5`, so the non-editable Docker install works.
- `download.py` follows the spec. It uses an unredirected Basic auth header and a timeout, extracts only the two named members, and cleans up `.part` and `.zip` files on failure. The key never goes into a message.
- `colombianize` follows steps 1-7 with one seeded rng, checks that `now` is tz-aware and `customers` is not too large, and leaves `raw` unmodified. Tests cover the acceptance criteria, and `AGENTS.md` is updated.

## Findings
None.

## Notes
- If extraction fails after `fraudTrain.csv` is written but before `fraudTest.csv` is, the first CSV stays in `data_dir`. The next call still downloads again because both files must exist. This is harmless, and the spec only asks for `.part` and `.zip` cleanup.
- `colombianize` assumes every sampled customer has at least one row in the window. The spec makes the same assumption.
