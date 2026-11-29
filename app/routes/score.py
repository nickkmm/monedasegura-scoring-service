"""POST /score: the fraud probability of one transaction, from the model in memory."""

import logging
import time

from fastapi import APIRouter, Depends

from app.features import to_row
from app.problems import ProblemError
from app.schemas import ScoreRequest, ScoreResponse
from app.serving import ModelRegistry, get_registry

logger = logging.getLogger(__name__)

router = APIRouter(tags=["scoring"])


@router.post("/score", response_model=ScoreResponse, operation_id="scoreTransaction")
def score_transaction(
    req: ScoreRequest,
    registry: ModelRegistry = Depends(get_registry),  # noqa: B008 - FastAPI dependency
) -> ScoreResponse:
    # One reference for the whole request, so an activation mid-request cannot mix versions.
    loaded = registry.current
    if loaded is None:
        raise ProblemError(503, "Service Unavailable", "No model loaded")

    t0 = time.perf_counter()
    p = float(loaded.booster.predict(to_row(req.features))[0])
    score = round(min(max(p, 0.0), 1.0), 4)
    latency_ms = round((time.perf_counter() - t0) * 1000)

    logger.debug(
        "Scored transactionId=%s model=%s score=%s latencyMs=%d",
        req.transaction_id,
        loaded.version,
        score,
        latency_ms,
    )
    return ScoreResponse(
        transaction_id=req.transaction_id,
        score=score,
        model_version=loaded.version,
        latency_ms=latency_ms,
    )
