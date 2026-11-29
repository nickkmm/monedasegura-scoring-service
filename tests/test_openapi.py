from app.main import app

# The six operations of scoring-api.yaml, copied by hand so a rename or a new route fails here.
CONTRACT_OPERATIONS = {
    ("POST", "/score", "scoreTransaction"),
    ("POST", "/retrain", "retrainModel"),
    ("GET", "/active-model", "getActiveModel"),
    ("PUT", "/active-model", "setActiveModel"),
    ("GET", "/models/{version}", "getModel"),
    ("GET", "/health", "health"),
}


def test_operations_match_the_contract():
    paths = app.openapi()["paths"]

    operations = {
        (method.upper(), path, operation["operationId"])
        for path, methods in paths.items()
        for method, operation in methods.items()
        # tests/test_auth.py mounts a probe route on the shared app; it is not part of the API.
        if not path.startswith("/_test/")
    }

    assert operations == CONTRACT_OPERATIONS
