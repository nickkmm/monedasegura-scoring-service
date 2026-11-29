"""Pydantic models for monedasegura-infra/docs/api/scoring-api.yaml (components.schemas)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

VersionStr = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,20}$")]
Sha256Str = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Features(BaseModel):
    """Feature vector v1 (docs/features.md). Keys stay snake_case, as in the contract."""

    model_config = ConfigDict(extra="forbid")

    amount: float = Field(ge=0)
    amount_vs_avg_30d: float = Field(ge=0)
    spend_24h: float = Field(ge=0)
    tx_count_5m: int = Field(ge=0)
    tx_count_1h: int = Field(ge=0)
    same_amount_counterparty_10m: int = Field(ge=0)
    minutes_since_prev: float = Field(ge=0)
    km_from_home: float = Field(ge=0)
    km_from_prev: float = Field(ge=0)
    implied_speed_kmh: float = Field(ge=0, le=2000)
    hour_of_day: int = Field(ge=0, le=23)
    is_night: bool
    category: str
    is_new_device: bool
    device_age_days: float = Field(ge=0)
    customers_on_device: int = Field(ge=1)
    failed_logins_1h: int = Field(ge=0)
    password_changed_24h: bool
    account_age_days: float = Field(ge=0)


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ScoreRequest(CamelModel):
    transaction_id: UUID
    features: Features


class ScoreResponse(CamelModel):
    transaction_id: UUID
    score: float = Field(ge=0, le=1)
    model_version: str
    latency_ms: int = Field(ge=0)


class TrainingRow(CamelModel):
    features: Features
    label: Literal[0, 1]


class RetrainRequest(CamelModel):
    version: VersionStr
    trigger: Literal["SCHEDULED", "MANUAL"]
    rows: list[TrainingRow] = Field(min_length=1)
    validation_fraction: float = Field(default=0.2, ge=0.1, le=0.5)
    random_seed: int = 42


class Metrics(CamelModel):
    pr_auc: float = Field(ge=0, le=1)
    roc_auc: float | None = Field(default=None, ge=0, le=1)
    precision: float = Field(ge=0, le=1)
    recall: float = Field(ge=0, le=1)
    rows: int = Field(ge=0)
    positives: int = Field(ge=0)
    feature_importance: dict[str, float]


class TrainedModel(CamelModel):
    version: str
    algorithm: Literal["LIGHTGBM"]
    artifact_uri: str
    sha256: Sha256Str
    feature_schema_version: str
    metrics: Metrics
    trained_at: datetime


class SetActiveModelRequest(CamelModel):
    version: VersionStr
    artifact_uri: str
    sha256: Sha256Str


class ActiveModel(CamelModel):
    version: str
    loaded_at: datetime


class Health(CamelModel):
    status: Literal["UP", "DEGRADED"]
    active_model: str | None
