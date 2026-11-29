"""Immutable model files and metadata in the S3 `models` bucket ({version}/model.txt, .json)."""

import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings, get_settings

_MISSING_KEY_CODES = {"404", "NoSuchKey", "NotFound"}
_MISSING_ARTIFACT_CODES = _MISSING_KEY_CODES | {"NoSuchBucket"}


class StorageError(Exception):
    pass


class VersionExistsError(StorageError):
    pass


class ArtifactNotFoundError(StorageError):
    pass


class ModelNotFoundError(StorageError):
    pass


@dataclass(frozen=True)
class StoredModel:
    artifact_uri: str
    sha256: str


def _error_code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _parse_s3_uri(uri: str) -> tuple[str, str]:
    prefix = "s3://"
    if not uri.startswith(prefix):
        raise ValueError(f"Not an s3:// URI: {uri!r}")
    bucket, _, key = uri[len(prefix) :].partition("/")
    if not bucket or not key:
        raise ValueError(f"S3 URI needs a bucket and a key: {uri!r}")
    return bucket, key


class ModelStore:
    def __init__(self, client, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    @classmethod
    def from_settings(cls, settings: Settings) -> "ModelStore":
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(
                s3={"addressing_style": "path"},
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 2},
            ),
        )
        return cls(client, settings.s3_bucket)

    @staticmethod
    def _model_key(version: str) -> str:
        return f"{version}/model.txt"

    @staticmethod
    def _metadata_key(version: str) -> str:
        return f"{version}/metadata.json"

    def _key_exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if _error_code(error) in _MISSING_KEY_CODES:
                return False
            raise
        return True

    def exists(self, version: str) -> bool:
        return self._key_exists(self._model_key(version)) or self._key_exists(
            self._metadata_key(version)
        )

    def put_model(self, version: str, model_text: str, metadata: dict[str, Any]) -> StoredModel:
        if self.exists(version):
            raise VersionExistsError(f"Model version {version!r} already exists")
        model_bytes = model_text.encode("utf-8")
        sha256 = hashlib.sha256(model_bytes).hexdigest()
        model_key = self._model_key(version)
        uri = f"s3://{self.bucket}/{model_key}"
        self.client.put_object(
            Bucket=self.bucket, Key=model_key, Body=model_bytes, ContentType="text/plain"
        )
        body = json.dumps({**metadata, "artifactUri": uri, "sha256": sha256}, sort_keys=True)
        self.client.put_object(
            Bucket=self.bucket,
            Key=self._metadata_key(version),
            Body=body.encode("utf-8"),
            ContentType="application/json",
        )
        return StoredModel(uri, sha256)

    def get_artifact(self, artifact_uri: str) -> bytes:
        bucket, key = _parse_s3_uri(artifact_uri)
        try:
            response = self.client.get_object(Bucket=bucket, Key=key)
        except ClientError as error:
            if _error_code(error) in _MISSING_ARTIFACT_CODES:
                raise ArtifactNotFoundError(f"Artifact not found: {artifact_uri}") from error
            raise
        return response["Body"].read()

    def get_metadata(self, version: str) -> dict[str, Any]:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self._metadata_key(version))
        except ClientError as error:
            if _error_code(error) in _MISSING_KEY_CODES:
                raise ModelNotFoundError(f"Model version {version!r} not found") from error
            raise
        return json.loads(response["Body"].read().decode("utf-8"))


@lru_cache
def get_store() -> ModelStore:
    return ModelStore.from_settings(get_settings())
