"""POST /retrain and GET /models/{version}: train candidate models and read their metadata."""

import logging
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import TypeAdapter, ValidationError

from app.features import CATEGORIES, FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from app.problems import ProblemError
from app.schemas import RetrainRequest, TrainedModel, VersionStr
from app.storage import ModelNotFoundError, ModelStore, VersionExistsError, get_store
from app.training import InsufficientDataError, train

logger = logging.getLogger(__name__)

router = APIRouter(tags=["models"])

_version_adapter = TypeAdapter(VersionStr)


def _version_exists(version: str) -> ProblemError:
    return ProblemError(409, "Conflict", f"Model version {version} already exists")


@router.post("/retrain", status_code=201, response_model=TrainedModel, operation_id="retrainModel")
def retrain_model(
    body: RetrainRequest,
    store: ModelStore = Depends(get_store),  # noqa: B008 - FastAPI dependency
) -> TrainedModel:
    started = time.perf_counter()
    version = body.version
    # Checked before training, so a duplicate version never costs a training run.
    if store.exists(version):
        raise _version_exists(version)

    try:
        result = train(body.rows, body.validation_fraction, body.random_seed)
    except InsufficientDataError as exc:
        raise ProblemError(422, "Unprocessable Content", exc.detail) from exc

    metadata = {
        "version": version,
        "algorithm": "LIGHTGBM",
        "trigger": body.trigger,
        "featureSchemaVersion": FEATURE_SCHEMA_VERSION,
        "featureNames": list(FEATURE_NAMES),
        "categories": {"category": list(CATEGORIES)},
        "metrics": result.metrics.model_dump(by_alias=True),
        "trainedAt": datetime.now(UTC).isoformat(),
        "randomSeed": body.random_seed,
        "validationFraction": body.validation_fraction,
        "bestIteration": result.best_iteration,
    }
    try:
        stored = store.put_model(version, result.model_text, metadata)
    except VersionExistsError as exc:
        raise _version_exists(version) from exc

    # Built from the stored metadata, so it matches what GET /models/{version} returns later.
    trained = TrainedModel.model_validate(
        {**metadata, "artifactUri": stored.artifact_uri, "sha256": stored.sha256}
    )
    logger.info(
        "Trained model version=%s trigger=%s rows=%d positives=%d prAuc=%.4f duration_ms=%d",
        version,
        body.trigger,
        result.metrics.rows,
        result.metrics.positives,
        result.metrics.pr_auc,
        round((time.perf_counter() - started) * 1000),
    )
    return trained


@router.get("/models/{version}", response_model=TrainedModel, operation_id="getModel")
def get_model(
    version: str,
    store: ModelStore = Depends(get_store),  # noqa: B008 - FastAPI dependency
) -> TrainedModel:
    not_found = ProblemError(404, "Not Found", f"Model version {version} not found")
    # The contract lists no 400 here: a version that can't exist is not found, and never hits S3.
    try:
        _version_adapter.validate_python(version)
    except ValidationError as exc:
        raise not_found from exc
    try:
        metadata = store.get_metadata(version)
    except ModelNotFoundError as exc:
        raise not_found from exc
    return TrainedModel.model_validate(metadata)
