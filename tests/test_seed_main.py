"""Unit tests of the seed job's main(), with fakes for the dataset, the transform and Postgres."""

from pathlib import Path

import pytest
from seed_factories import make_sparkov

import app.seed.__main__ as seed_main
from app.seed.download import DatasetUnavailableError
from app.seed.load import LoadResult, SchemaMissingError
from app.seed.transform import colombianize

DATABASE_URL = "postgresql://seed:db-secret-pw@db.example:5432/monedasegura"
KAGGLE_KEY = "kaggle-secret-key"
SEED_VARS = ("SEED_CUSTOMERS", "SEED_MONTHS", "SEED_RANDOM_SEED", "USD_TO_COP", "SEED_DATA_DIR")


class FakeConnection:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True


@pytest.fixture
def calls(monkeypatch):
    """Fake every step of main() and record what each one received."""
    recorded = {"connections": []}
    for name in ("DATABASE_URL", "KAGGLE_USERNAME", "KAGGLE_KEY", *SEED_VARS):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("KAGGLE_USERNAME", "seed-user")
    monkeypatch.setenv("KAGGLE_KEY", KAGGLE_KEY)

    def fake_ensure_dataset(data_dir, username, key):
        recorded["ensure_dataset"] = (data_dir, username, key)
        return data_dir / "fraudTrain.csv", data_dir / "fraudTest.csv"

    def fake_read_sparkov(paths):
        recorded["read_sparkov"] = paths
        return make_sparkov(20, 12)

    def fake_colombianize(raw, **kwargs):
        recorded["colombianize"] = kwargs
        return colombianize(raw, **{**kwargs, "customers": 5})

    def fake_connect(url):
        recorded["connect"] = url
        conn = FakeConnection()
        recorded["connections"].append(conn)
        return conn

    def fake_load(conn, data):
        recorded["load"] = conn
        return LoadResult(len(data.customers), 0, len(data.transactions), 0)

    monkeypatch.setattr(seed_main, "ensure_dataset", fake_ensure_dataset)
    monkeypatch.setattr(seed_main, "read_sparkov", fake_read_sparkov)
    monkeypatch.setattr(seed_main, "colombianize", fake_colombianize)
    monkeypatch.setattr(seed_main.psycopg, "connect", fake_connect)
    monkeypatch.setattr(seed_main, "load", fake_load)
    return recorded


def _assert_no_secrets(capsys, caplog):
    out, err = capsys.readouterr()
    for text in (out, err, caplog.text):
        assert DATABASE_URL not in text
        assert "db-secret-pw" not in text
        assert KAGGLE_KEY not in text
    return err


def _assert_one_line_failure(err):
    lines = err.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("seed job failed: ")
    assert "Traceback" not in err


@pytest.mark.parametrize("value", [None, ""])
def test_missing_database_url_exits_2_before_the_download(monkeypatch, calls, capsys, value):
    if value is None:
        monkeypatch.delenv("DATABASE_URL")
    else:
        monkeypatch.setenv("DATABASE_URL", value)

    assert seed_main.main() == 2

    assert "ensure_dataset" not in calls
    err = capsys.readouterr().err
    _assert_one_line_failure(err)
    assert "DATABASE_URL" in err


def test_a_non_integer_seed_var_exits_2_before_the_download(monkeypatch, calls, capsys):
    monkeypatch.setenv("SEED_MONTHS", "six")

    assert seed_main.main() == 2

    assert "ensure_dataset" not in calls
    err = capsys.readouterr().err
    _assert_one_line_failure(err)
    assert "SEED_MONTHS" in err


def test_dataset_unavailable_exits_2(monkeypatch, calls, capsys, caplog):
    def unavailable(data_dir, username, key):
        raise DatasetUnavailableError("the Sparkov dataset is missing")

    monkeypatch.setattr(seed_main, "ensure_dataset", unavailable)

    assert seed_main.main() == 2

    err = _assert_no_secrets(capsys, caplog)
    _assert_one_line_failure(err)
    assert "the Sparkov dataset is missing" in err
    assert "connect" not in calls


def test_schema_missing_exits_3(monkeypatch, calls, capsys, caplog):
    def missing(conn, data):
        raise SchemaMissingError("run the decision-service migrations first")

    monkeypatch.setattr(seed_main, "load", missing)

    assert seed_main.main() == 3

    err = _assert_no_secrets(capsys, caplog)
    _assert_one_line_failure(err)
    assert "run the decision-service migrations first" in err
    assert calls["connections"][0].closed


def test_success_exits_0_with_the_defaults(calls, capsys, caplog):
    caplog.set_level("INFO")

    assert seed_main.main() == 0

    assert calls["ensure_dataset"] == (Path("/data"), "seed-user", KAGGLE_KEY)
    kwargs = calls["colombianize"]
    assert {k: kwargs[k] for k in ("customers", "months", "random_seed", "usd_to_cop")} == {
        "customers": 200,
        "months": 6,
        "random_seed": 42,
        "usd_to_cop": 4000,
    }
    assert kwargs["now"].tzinfo is not None
    assert kwargs["now"].tzinfo.key == "America/Bogota"
    assert calls["connect"] == DATABASE_URL
    assert calls["load"] is calls["connections"][0]
    assert calls["connections"][0].closed
    _assert_no_secrets(capsys, caplog)
    assert "inserted" in caplog.text


def test_env_values_reach_ensure_dataset_and_colombianize(monkeypatch, calls, capsys, caplog):
    monkeypatch.setenv("SEED_CUSTOMERS", "5")
    monkeypatch.setenv("SEED_MONTHS", "3")
    monkeypatch.setenv("SEED_RANDOM_SEED", "7")
    monkeypatch.setenv("USD_TO_COP", "3900")
    monkeypatch.setenv("SEED_DATA_DIR", "/tmp/sparkov")

    assert seed_main.main() == 0

    assert calls["ensure_dataset"] == (Path("/tmp/sparkov"), "seed-user", KAGGLE_KEY)
    kwargs = calls["colombianize"]
    assert {k: kwargs[k] for k in ("customers", "months", "random_seed", "usd_to_cop")} == {
        "customers": 5,
        "months": 3,
        "random_seed": 7,
        "usd_to_cop": 3900,
    }
    _assert_no_secrets(capsys, caplog)


def test_empty_optional_vars_count_as_unset(monkeypatch, calls):
    for name in ("KAGGLE_USERNAME", "KAGGLE_KEY", *SEED_VARS):
        monkeypatch.setenv(name, "")

    assert seed_main.main() == 0

    assert calls["ensure_dataset"] == (Path("/data"), None, None)
    assert calls["colombianize"]["customers"] == 200
