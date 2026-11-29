"""The model being served, kept in memory only (monedasegura-infra/docs/model.md §8)."""

import hashlib
import logging
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime

import lightgbm
from fastapi import Request

from app.features import CATEGORIES, FEATURE_NAMES, default_features, to_frame
from app.problems import ProblemError
from app.storage import ArtifactNotFoundError, ModelStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedModel:
    version: str
    booster: lightgbm.Booster
    loaded_at: datetime


class ModelRegistry:
    """Starts empty. Readers take one reference to `current` and use only that one."""

    def __init__(self) -> None:
        self.current: LoadedModel | None = None
        self._lock = threading.Lock()

    def activate(
        self, version: str, artifact_uri: str, sha256: str, store: ModelStore
    ) -> LoadedModel:
        started = time.perf_counter()
        try:
            booster = self._load_checked(artifact_uri, sha256, store)
        except ProblemError as error:
            logger.warning(
                "Model %s from %s was not activated: %s", version, artifact_uri, error.detail
            )
            raise
        loaded = LoadedModel(version, booster, datetime.now(UTC))
        with self._lock:
            self.current = loaded
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info("Activated model %s from %s in %.1f ms", version, artifact_uri, elapsed_ms)
        return loaded

    @staticmethod
    def _load_checked(artifact_uri: str, sha256: str, store: ModelStore) -> lightgbm.Booster:
        try:
            data = store.get_artifact(artifact_uri)
        except ArtifactNotFoundError as error:
            raise ProblemError(404, "Not Found", f"No model file at {artifact_uri}") from error
        except ValueError as error:
            raise ProblemError(400, "Bad Request", str(error)) from error

        if hashlib.sha256(data).hexdigest() != sha256:
            raise ProblemError(422, "Unprocessable Content", f"SHA-256 mismatch for {artifact_uri}")

        try:
            booster = lightgbm.Booster(model_str=data.decode("utf-8"))
        except Exception as error:
            raise ProblemError(422, "Unprocessable Content", "Invalid model file") from error

        # /score encodes `category` as its index in CATEGORIES, so the stored order must match.
        if booster.feature_name() != list(FEATURE_NAMES) or booster.pandas_categorical != [
            list(CATEGORIES)
        ]:
            raise ProblemError(
                422, "Unprocessable Content", "Model was trained on a different feature vector"
            )

        try:
            booster.predict(to_frame([default_features()]))
        except Exception as error:
            raise ProblemError(
                422, "Unprocessable Content", "Model failed the warm-up prediction"
            ) from error
        return booster


def get_registry(request: Request) -> ModelRegistry:
    return request.app.state.registry
