# Feedback 1

From @NSP2007 after the job escalated.

User's words (verbatim): "agrega el seguro por favor"

The option the user chose, as it was proposed to them: `/score` now encodes with `to_row`, which trusts that the model's stored category order matches `CATEGORIES` and skips LightGBM's own category check. Add a safeguard at activation: when `PUT /active-model` loads a model, in addition to the existing feature-name check, verify that the model's stored categorical values/order (for every categorical feature) match the ones `to_row`/`to_frame` use. If they differ, reject the model with 422 "Model was trained on a different feature vector" (or an equally clear detail), keep the previous model serving, and add tests for both the matching and the mismatching case. No contract change: that 422 is already the documented "different feature vector" case.
