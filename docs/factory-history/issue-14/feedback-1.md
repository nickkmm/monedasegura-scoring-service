# Feedback 1

From @LauCZ41 after the job escalated.

Return 404 for invalid versions in GET /models/{version}, so the route matches the contract in scoring-api.yaml (which lists only 200, 401 and 404). Keep everything else as it is.
