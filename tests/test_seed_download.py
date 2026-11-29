import base64
import io
import urllib.request
import zipfile

import pytest

from app.seed.download import DATASET_URL, DatasetUnavailableError, ensure_dataset

TRAIN = b"trans_num,amt\na,1.0\n"
TEST = b"trans_num,amt\nb,2.0\n"


def _zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buffer.getvalue()


class FakeOpener:
    def __init__(self, body: bytes):
        self.body = body
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        return io.BytesIO(self.body)


def _never(request, timeout):
    raise AssertionError("opener must not be called")


def test_existing_csvs_are_returned_without_network(tmp_path):
    (tmp_path / "fraudTrain.csv").write_bytes(TRAIN)
    (tmp_path / "fraudTest.csv").write_bytes(TEST)

    paths = ensure_dataset(tmp_path, None, None, opener=_never)

    assert paths == (tmp_path / "fraudTrain.csv", tmp_path / "fraudTest.csv")


def test_missing_files_and_no_credentials_raise(tmp_path):
    with pytest.raises(DatasetUnavailableError) as error:
        ensure_dataset(tmp_path, None, None, opener=_never)

    message = str(error.value)
    for text in ("KAGGLE_USERNAME", "KAGGLE_KEY", "fraudTrain.csv", "fraudTest.csv"):
        assert text in message


def test_downloads_and_extracts_the_two_csvs(tmp_path):
    data_dir = tmp_path / "data"
    opener = FakeOpener(_zip({"fraudTrain.csv": TRAIN, "fraudTest.csv": TEST}))

    train, test = ensure_dataset(data_dir, "user", "s3cret", opener=opener)

    assert sorted(p.name for p in data_dir.iterdir()) == ["fraudTest.csv", "fraudTrain.csv"]
    assert train.read_bytes() == TRAIN
    assert test.read_bytes() == TEST
    [(request, timeout)] = opener.requests
    assert request.full_url == DATASET_URL
    assert timeout == 60
    expected = "Basic " + base64.b64encode(b"user:s3cret").decode()
    assert request.get_header("Authorization") == expected
    # Unredirected: urllib's redirect handler only copies `request.headers` to the new request.
    assert "Authorization" not in request.headers
    redirected = urllib.request.HTTPRedirectHandler().redirect_request(
        request, None, 302, "Found", {}, "https://storage.example/fraud-detection.zip"
    )
    assert not redirected.has_header("Authorization")


def test_ignores_members_outside_the_two_csvs(tmp_path):
    data_dir = tmp_path / "data"
    body = _zip({"fraudTrain.csv": TRAIN, "fraudTest.csv": TEST, "../evil.csv": b"x"})

    ensure_dataset(data_dir, "user", "s3cret", opener=FakeOpener(body))

    assert not (tmp_path / "evil.csv").exists()
    assert sorted(p.name for p in data_dir.iterdir()) == ["fraudTest.csv", "fraudTrain.csv"]


def test_missing_member_raises_without_leaking_the_key(tmp_path):
    body = _zip({"fraudTrain.csv": TRAIN})

    with pytest.raises(DatasetUnavailableError) as error:
        ensure_dataset(tmp_path, "user", "s3cret", opener=FakeOpener(body))

    assert "fraudTest.csv" in str(error.value)
    assert "s3cret" not in str(error.value)
    assert "s3cret" not in repr(error.value)
    assert list(tmp_path.iterdir()) == []
