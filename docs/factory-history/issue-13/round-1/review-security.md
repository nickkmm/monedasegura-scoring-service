VERDICT: PASS

## Summary
- Adds the first half of the seed job: the Kaggle download of Sparkov plus a seeded sample that is turned into Colombian `customer`/`transaction` frames.
- The Kaggle credential is sent with `add_unredirected_header`, so it is not forwarded on Kaggle's redirect to the storage host. It never appears in messages, logs or reprs.
- Zip extraction writes only the two fixed CSV names via `ZipFile.open`. There is no `extractall` and no path taken from the archive, so zip-slip is not possible (a test covers `../evil.csv`).
- The output contains no Sparkov identity columns (`cc_num`, `first`, `last`, `street`). Names and document numbers are fictitious.
- No secrets, datasets or model files are committed. The only new dependency is `tzdata==2026.5`, a maintained PSF package that is needed.

## Findings
None.

## Notes
- `app/seed/download.py:42`: if extraction fails after the first CSV is written, the `.part`/`.zip` files are removed but the partial `fraudTrain.csv` is left. This is harmless because the next run sees `fraudTest.csv` missing and downloads again. A cleanup could be added later if this matters.
- `app/seed/download.py:63`: members are streamed without a size cap, so a hostile archive could fill the disk (a zip bomb). The source is a fixed HTTPS Kaggle URL with default certificate verification, so the risk is low. A size cap could be added if the source ever becomes configurable.
- `app/seed/transform.py:125`: customer ids are `uuid5(SEED_NAMESPACE, f"customer:{cc_num}")`, a deterministic hash of the card number with a public namespace. Anyone with a candidate card number could confirm it by hashing. Sparkov card numbers are synthetic, so this is acceptable for seed data. Don't reuse this pattern for real card numbers.
- When the load task wires `main()`, make sure `KAGGLE_KEY` comes only from the environment and is never echoed in startup logs or settings reprs.
