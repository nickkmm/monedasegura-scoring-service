import hashlib
import json

import pytest

from app.config import Settings, get_settings
from app.storage import (
    ArtifactNotFoundError,
    ModelNotFoundError,
    ModelStore,
    StorageError,
    StoredModel,
    VersionExistsError,
    get_store,
)

MODEL_TEXT = "tree..."
METADATA = {"featureNames": ["amount", "hour_of_day"]}


def test_put_model_writes_model_and_metadata(model_store):
    stored = model_store.put_model("v1", MODEL_TEXT, METADATA)

    sha256 = hashlib.sha256(MODEL_TEXT.encode()).hexdigest()
    assert stored == StoredModel("s3://models/v1/model.txt", sha256)
    client = model_store.client
    model = client.head_object(Bucket="models", Key="v1/model.txt")
    assert model["ContentType"] == "text/plain"
    metadata_object = client.get_object(Bucket="models", Key="v1/metadata.json")
    assert metadata_object["ContentType"] == "application/json"
    metadata = json.loads(metadata_object["Body"].read())
    assert metadata == {**METADATA, "artifactUri": stored.artifact_uri, "sha256": sha256}


def test_put_model_does_not_mutate_metadata(model_store):
    metadata = {"featureNames": ["amount"]}

    model_store.put_model("v1", MODEL_TEXT, metadata)

    assert metadata == {"featureNames": ["amount"]}


def test_existing_version_is_never_overwritten(model_store):
    model_store.put_model("v1", MODEL_TEXT, METADATA)

    with pytest.raises(VersionExistsError) as raised:
        model_store.put_model("v1", "other", {"featureNames": []})

    assert isinstance(raised.value, StorageError)
    assert model_store.get_artifact("s3://models/v1/model.txt") == MODEL_TEXT.encode()
    assert model_store.get_metadata("v1")["featureNames"] == METADATA["featureNames"]


def test_exists_before_and_after_upload(model_store):
    assert model_store.exists("v1") is False

    model_store.put_model("v1", MODEL_TEXT, METADATA)

    assert model_store.exists("v1") is True


def test_metadata_alone_marks_the_version_as_existing(model_store):
    model_store.client.put_object(Bucket="models", Key="v2/metadata.json", Body=b"{}")

    assert model_store.exists("v2") is True
    with pytest.raises(VersionExistsError):
        model_store.put_model("v2", MODEL_TEXT, METADATA)
    assert "Contents" not in model_store.client.list_objects_v2(
        Bucket="models", Prefix="v2/model.txt"
    )


def test_get_artifact_returns_exact_utf8_bytes(model_store):
    text = "tree=0\nsplit_feature=ciudad_bogotá ñ €\n"

    stored = model_store.put_model("v1", text, METADATA)

    assert model_store.get_artifact(stored.artifact_uri) == text.encode("utf-8")


def test_get_artifact_missing_object_or_bucket(model_store):
    with pytest.raises(ArtifactNotFoundError):
        model_store.get_artifact("s3://models/missing/model.txt")
    with pytest.raises(ArtifactNotFoundError):
        model_store.get_artifact("s3://no-such-bucket/v1/model.txt")


@pytest.mark.parametrize("uri", ["http://x", "s3://", "s3://models", "s3://models/"])
def test_get_artifact_rejects_invalid_uris(model_store, uri):
    with pytest.raises(ValueError):
        model_store.get_artifact(uri)


def test_get_metadata(model_store):
    stored = model_store.put_model("v1", MODEL_TEXT, METADATA)

    metadata = model_store.get_metadata("v1")

    assert metadata["featureNames"] == METADATA["featureNames"]
    assert metadata["artifactUri"] == stored.artifact_uri
    assert metadata["sha256"] == stored.sha256


def test_get_metadata_missing_version(model_store):
    with pytest.raises(ModelNotFoundError) as raised:
        model_store.get_metadata("nope")

    assert isinstance(raised.value, StorageError)


@pytest.fixture
def clean_caches():
    get_settings.cache_clear()
    get_store.cache_clear()
    yield
    get_settings.cache_clear()
    get_store.cache_clear()


def test_get_store_is_cached_and_lazy(monkeypatch, clean_caches):
    monkeypatch.setenv("S3_ENDPOINT", "http://localhost:8333")
    monkeypatch.setenv("S3_BUCKET", "models-test")
    monkeypatch.setenv("S3_ACCESS_KEY", "key")
    monkeypatch.setenv("S3_SECRET_KEY", "secret")

    def no_network(*args, **kwargs):
        raise AssertionError("get_store() must not make a network call")

    monkeypatch.setattr("botocore.endpoint.Endpoint.make_request", no_network)

    first = get_store()

    assert get_store() is first
    assert first.bucket == "models-test"
    assert first.client.meta.endpoint_url == "http://localhost:8333"


def test_from_settings_configures_the_client():
    settings = Settings(
        s3_endpoint="http://localhost:8333",
        s3_bucket="models",
        s3_access_key="key",
        s3_secret_key="secret",
    )

    store = ModelStore.from_settings(settings)

    config = store.client.meta.config
    assert config.s3["addressing_style"] == "path"
    assert config.connect_timeout == 5
    assert config.read_timeout == 30
    assert config.retries["total_max_attempts"] == 3
    assert store.client.meta.region_name == "us-east-1"
    assert store.bucket == settings.s3_bucket
