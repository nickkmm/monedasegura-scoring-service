DECISION: ACCEPT
RISK: medium
SURFACES: security
RESCOPED: no

## Summary
- Accepted as written: this is the first half of the seed job (download, sample, colombianize), and it fits in one PR.
- The issue matches `docs/data.md` §1-2 and the `customer` and `transaction` tables in `docs/model.md` §2. No contract or doc change is needed.
- Dependency #10 (settings and service token) is merged into `develop`.
- Risk is medium: there are several new modules, a package restructure and a data transformation that must be deterministic.
- Surface is security: the download uses Kaggle credentials from the environment and extracts a downloaded zip.

## Scope
Build what the issue describes, with no changes:
- Turn `app/seed.py` into the package `app/seed/`. `python -m app.seed` and the image's `seed` command keep running today's stub (prints "not implemented", exits 1).
- `download.py`: `ensure_dataset(data_dir, username, key, opener=urlopen)`.
  - If both CSVs are already in the data dir, return them without touching the network.
  - Otherwise download from Kaggle with HTTP Basic auth, streaming to a `.part` file, rename it when complete, extract only `fraudTrain.csv` and `fraudTest.csv`, then delete the zip.
  - With no files and no credentials, raise `DatasetUnavailableError` with the message the issue gives. Standard library only.
- `geo.py`: the 16 cities exactly as listed, plus `haversine_km`, `initial_bearing_deg` and `destination_point` on a spherical earth (R = 6371 km).
- `names.py`: at least 40 Colombian first names and 40 surnames. A full name is `first surname1 surname2`.
- `transform.py`: `read_sparkov(paths)` reads only the listed columns. `colombianize(...)` returns `SeedData(customers, transactions)` and follows steps 1-7 exactly.
  - Every random draw comes from one `numpy.random.default_rng(random_seed)`.
  - The date shift is a whole number of weeks, then localized to `America/Bogota`.
  - Ids are uuid5 values under a fixed `SEED_NAMESPACE`.
  - Column lists and their order are exactly as specified. `cc_num`, the original names and the addresses are never output.
- Tests cover acceptance criteria 1-7. They use a synthetic Sparkov-shaped DataFrame from `tests/seed_factories.py` and a fake opener serving an in-memory zip. Tests never use the network, the real dataset or the sibling repo.

Notes for the spec writer:
- `pyproject.toml` has `packages = ["app"]`. A non-editable install (the Docker image) would leave out `app.seed`, so package discovery must include subpackages.
- The image needs `America/Bogota` to resolve, either through system tzdata or the `tzdata` package.
- Zip extraction should only write the two expected file names into `data_dir`, never paths taken from the archive.
- The Kaggle key must never be logged or put in an error message.

Left out, as the issue says: writing to Postgres, the real `main()` entry point, devices, session events, features, training and the simulator.

## Why
The issue is a precise, self-contained slice of `docs/data.md` §2. Its column lists match `docs/model.md` §2: `customer` has id, full_name, document_number, country, home_city, home coordinates and created_at; `transaction` has `device_id` null only for `SEED_DATASET` rows and `idempotency_key` = `trans_num`. The current `app/seed.py` is a 16-line stub, and `numpy` and `pandas` are already dependencies, so the work is new, contained modules plus tests, and it can be reviewed as one PR.

## Questions
