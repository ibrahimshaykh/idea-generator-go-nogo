"""M11 configuration: loads and VALIDATES the ConfigMap files mounted at /config (harness/15 section 0.3).

Not hot-reloaded: a new ConfigMap needs a rollout. This is the only module allowed to read the environment.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

DIMS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
GOALS = ("startup", "portfolio", "course_project")
HUNDRED = Decimal(100)
ONE = Decimal(1)
ZERO = Decimal(0)


class ConfigError(Exception):
    """The ConfigMap is missing or invalid: /ready must fail and /verdict must refuse."""


@dataclass(frozen=True)
class Config:
    weights_version: str
    presets: dict[str, tuple[Decimal, ...]]  # goal -> six weights in DIMS order, summing to 100
    t_go: Decimal
    t_no: Decimal
    floor: Decimal
    confidence_min: Decimal
    conf_mean_weight: Decimal
    conf_coverage_weight: Decimal
    source_target: Decimal
    score_penalty: Decimal
    score_penalty_cap: Decimal
    confidence_penalty: Decimal
    weight_delta: Decimal
    score_delta: Decimal
    duplicate_differentiation_min: Decimal
    rubric_set: str


def config_dir() -> Path:
    return Path(os.environ.get("CONFIG_DIR", "/config"))


def _num(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{name} must be a number, got {value!r}")
    return Decimal(str(value))


def _read(directory: Path, name: str) -> dict[str, Any]:
    path = directory / name
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping")
    return data


def _section(data: dict[str, Any], key: str, where: str) -> dict[str, Any]:
    section = data.get(key)
    if not isinstance(section, dict):
        raise ConfigError(f"{where}: '{key}' must be a mapping")
    return section


def load_config(directory: Path | None = None) -> Config:
    directory = directory or config_dir()
    weights = _read(directory, "weights.yaml")
    thresholds = _read(directory, "thresholds.yaml")
    rubrics = _read(directory, "rubric_versions.yaml")

    presets: dict[str, tuple[Decimal, ...]] = {}
    raw_presets = _section(weights, "presets", "weights.yaml")
    for goal in GOALS:
        row = _section(raw_presets, goal, "weights.yaml presets")
        if set(row) != set(DIMS):
            raise ConfigError(f"weights.yaml preset '{goal}' must define exactly {list(DIMS)}")
        values = tuple(_num(row[d], f"preset {goal}.{d}") for d in DIMS)
        if abs(sum(values) - HUNDRED) > Decimal("1e-9"):
            raise ConfigError(f"weights.yaml preset '{goal}' sums to {sum(values)}, must be 100")
        if any(v <= ZERO or v >= HUNDRED for v in values):
            raise ConfigError(f"weights.yaml preset '{goal}': every weight must be > 0 and < 100")
        presets[goal] = values
    version = weights.get("version")
    if not isinstance(version, str) or not version:
        raise ConfigError("weights.yaml: 'version' must be a non-empty string")

    conf = _section(thresholds, "confidence_weights", "thresholds.yaml")
    challenge = _section(thresholds, "challenge", "thresholds.yaml")
    sens = _section(thresholds, "sensitivity", "thresholds.yaml")
    t_go, t_no = _num(thresholds.get("T_go"), "T_go"), _num(thresholds.get("T_no"), "T_no")
    floor = _num(thresholds.get("floor"), "floor")
    conf_min = _num(thresholds.get("confidence_min"), "confidence_min")
    mean_w = _num(conf.get("mean_dimension_confidence"), "confidence_weights.mean_dimension_confidence")
    cover_w = _num(conf.get("source_coverage"), "confidence_weights.source_coverage")
    target = _num(conf.get("source_target"), "confidence_weights.source_target")
    penalty = _num(challenge.get("score_penalty"), "challenge.score_penalty")
    cap = _num(challenge.get("score_penalty_cap"), "challenge.score_penalty_cap")
    conf_penalty = _num(challenge.get("confidence_penalty"), "challenge.confidence_penalty")
    w_delta = _num(sens.get("weight_delta"), "sensitivity.weight_delta")
    s_delta = _num(sens.get("score_delta"), "sensitivity.score_delta")
    dup_min = _num(thresholds.get("duplicate_differentiation_min"), "duplicate_differentiation_min")

    if not ZERO <= t_no < t_go <= HUNDRED:
        raise ConfigError(f"thresholds must satisfy 0 <= T_no < T_go <= 100 (got T_no={t_no}, T_go={t_go})")
    if not ZERO <= floor <= Decimal(5):
        raise ConfigError(f"floor must be within 0..5 (got {floor})")
    if not ZERO <= conf_min <= ONE:
        raise ConfigError(f"confidence_min must be within 0..1 (got {conf_min})")
    if mean_w < ZERO or cover_w < ZERO or mean_w + cover_w != ONE:
        raise ConfigError("confidence_weights must be non-negative and sum to 1")
    if target <= ZERO:
        raise ConfigError("confidence_weights.source_target must be > 0")
    if min(penalty, cap, conf_penalty) < ZERO:
        raise ConfigError("challenge penalties must be >= 0")
    if not ZERO < w_delta < ONE or s_delta <= ZERO:
        raise ConfigError("sensitivity.weight_delta must be in (0,1) and sensitivity.score_delta > 0")
    if not ZERO <= dup_min <= Decimal(5):
        raise ConfigError("duplicate_differentiation_min must be within 0..5")

    rubric_set = rubrics.get("rubric_set")
    if not isinstance(rubric_set, str) or not rubric_set:
        raise ConfigError("rubric_versions.yaml: 'rubric_set' must be a non-empty string")

    return Config(
        weights_version=version,
        presets=presets,
        t_go=t_go,
        t_no=t_no,
        floor=floor,
        confidence_min=conf_min,
        conf_mean_weight=mean_w,
        conf_coverage_weight=cover_w,
        source_target=target,
        score_penalty=penalty,
        score_penalty_cap=cap,
        confidence_penalty=conf_penalty,
        weight_delta=w_delta,
        score_delta=s_delta,
        duplicate_differentiation_min=dup_min,
        rubric_set=rubric_set,
    )
