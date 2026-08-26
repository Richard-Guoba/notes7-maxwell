"""Deterministic, solver-neutral parameter-study definitions."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
from itertools import product
import json
import math
import re
from typing import Literal, Mapping, Sequence


JSONScalar = str | int | float | bool | None
JSONValue = JSONScalar | list["JSONValue"] | dict[str, "JSONValue"]
Goal = Literal["minimize", "maximize"]

_STUDY_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_OPERATORS = {
    "eq": lambda left, right: left == right,
    "ne": lambda left, right: left != right,
    "lt": lambda left, right: left < right,
    "le": lambda left, right: left <= right,
    "gt": lambda left, right: left > right,
    "ge": lambda left, right: left >= right,
    "in": lambda left, right: left in right,
    "not_in": lambda left, right: left not in right,
}


def canonical_json(value: object) -> str:
    """Return the byte-stable JSON representation used for identities."""

    _validate_json(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def stable_fingerprint(value: object) -> str:
    """Return a SHA-256 identity for a JSON-compatible value."""

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _validate_json(value: object, path: str = "$") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must be finite")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path} contains a non-string mapping key")
            _validate_json(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_json(item, f"{path}[{index}]")
        return
    raise TypeError(f"{path} contains unsupported value {type(value).__name__}")


@dataclass(frozen=True)
class FieldRef:
    """Reference a dotted path in the expanded case record."""

    path: str

    def __post_init__(self) -> None:
        _validate_path(self.path)


@dataclass(frozen=True)
class ParameterAxis:
    path: str
    values: tuple[JSONValue, ...]

    def __post_init__(self) -> None:
        _validate_path(self.path)
        if not self.values:
            raise ValueError("parameter axis values cannot be empty")
        _validate_json(self.values)


@dataclass(frozen=True)
class Constraint:
    """A declarative comparison that remains serializable and reproducible."""

    name: str
    left: FieldRef | JSONValue
    operator: str
    right: FieldRef | JSONValue

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("constraint name cannot be empty")
        if self.operator not in _OPERATORS:
            raise ValueError(f"unsupported constraint operator: {self.operator}")
        if not isinstance(self.left, FieldRef):
            _validate_json(self.left)
        if not isinstance(self.right, FieldRef):
            _validate_json(self.right)


@dataclass(frozen=True)
class RankingMetric:
    path: str
    goal: Goal
    weight: float = 1.0

    def __post_init__(self) -> None:
        _validate_path(self.path)
        if self.goal not in ("minimize", "maximize"):
            raise ValueError("ranking goal must be 'minimize' or 'maximize'")
        if not math.isfinite(self.weight) or self.weight <= 0:
            raise ValueError("ranking metric weight must be finite and positive")


@dataclass(frozen=True)
class StageConfig:
    resolution_path: str
    screening_resolution: int
    convergence_resolutions: tuple[int, ...]
    convergence_count: int = 1

    def __post_init__(self) -> None:
        _validate_path(self.resolution_path)
        if self.screening_resolution <= 0:
            raise ValueError("screening resolution must be positive")
        if not self.convergence_resolutions:
            raise ValueError("convergence resolutions cannot be empty")
        if any(value <= 0 for value in self.convergence_resolutions):
            raise ValueError("convergence resolutions must be positive")
        if tuple(sorted(set(self.convergence_resolutions))) != self.convergence_resolutions:
            raise ValueError("convergence resolutions must be unique and increasing")
        if self.convergence_count <= 0:
            raise ValueError("convergence count must be positive")


@dataclass(frozen=True)
class StudyConfig:
    study_id: str
    base_case: Mapping[str, JSONValue]
    parameter_axes: tuple[ParameterAxis, ...] = ()
    explicit_parameters: tuple[Mapping[str, JSONValue], ...] = ()
    constraints: tuple[Constraint, ...] = ()
    ranking_metrics: tuple[RankingMetric, ...] = ()
    stages: StageConfig | None = None

    def __post_init__(self) -> None:
        if not _STUDY_ID.fullmatch(self.study_id):
            raise ValueError("study_id must use lowercase letters, digits, '_' or '-'")
        _validate_json(self.base_case)
        if self.parameter_axes and self.explicit_parameters:
            raise ValueError("use parameter_axes or explicit_parameters, not both")
        paths = [axis.path for axis in self.parameter_axes]
        if len(paths) != len(set(paths)):
            raise ValueError("parameter axis paths must be unique")
        for parameters in self.explicit_parameters:
            _validate_parameter_map(parameters)

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> "StudyConfig":
        """Validate and construct the typed contract used by JSON/YAML loaders."""

        allowed = {
            "study_id",
            "base_case",
            "parameter_axes",
            "explicit_parameters",
            "constraints",
            "ranking_metrics",
            "stages",
        }
        unknown = set(record) - allowed
        if unknown:
            raise ValueError(f"unknown study configuration fields: {sorted(unknown)}")
        study_id = record.get("study_id")
        base_case = record.get("base_case")
        if not isinstance(study_id, str):
            raise TypeError("study_id must be a string")
        if not isinstance(base_case, Mapping):
            raise TypeError("base_case must be a mapping")

        axes: list[ParameterAxis] = []
        for axis in _record_sequence(record, "parameter_axes"):
            if not isinstance(axis, Mapping):
                raise TypeError("each parameter axis must be a mapping")
            path = axis.get("path")
            values = axis.get("values")
            if set(axis) != {"path", "values"} or not isinstance(path, str):
                raise ValueError("parameter axes require only 'path' and 'values'")
            if not isinstance(values, (list, tuple)):
                raise TypeError("parameter axis values must be a sequence")
            axes.append(ParameterAxis(path, tuple(values)))  # type: ignore[arg-type]

        explicit: list[Mapping[str, JSONValue]] = []
        for parameters in _record_sequence(record, "explicit_parameters"):
            if not isinstance(parameters, Mapping):
                raise TypeError("explicit parameters must be mappings")
            explicit.append(dict(parameters))  # type: ignore[arg-type]

        constraints: list[Constraint] = []
        for constraint in _record_sequence(record, "constraints"):
            if not isinstance(constraint, Mapping):
                raise TypeError("each constraint must be a mapping")
            if set(constraint) != {"name", "left", "operator", "right"}:
                raise ValueError("constraints require name, left, operator, and right")
            name = constraint["name"]
            operator = constraint["operator"]
            if not isinstance(name, str) or not isinstance(operator, str):
                raise TypeError("constraint name and operator must be strings")
            constraints.append(
                Constraint(
                    name,
                    _operand_from_record(constraint["left"]),
                    operator,
                    _operand_from_record(constraint["right"]),
                )
            )

        ranking: list[RankingMetric] = []
        for metric in _record_sequence(record, "ranking_metrics"):
            if not isinstance(metric, Mapping):
                raise TypeError("each ranking metric must be a mapping")
            if set(metric) - {"path", "goal", "weight"} or not {
                "path",
                "goal",
            }.issubset(metric):
                raise ValueError("ranking metrics require path and goal, plus optional weight")
            path = metric["path"]
            goal = metric["goal"]
            weight = metric.get("weight", 1.0)
            if not isinstance(path, str) or goal not in ("minimize", "maximize"):
                raise TypeError("ranking metric path and goal are invalid")
            if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                raise TypeError("ranking metric weight must be numeric")
            ranking.append(RankingMetric(path, goal, float(weight)))  # type: ignore[arg-type]

        stages_record = record.get("stages")
        stages = None
        if stages_record is not None:
            if not isinstance(stages_record, Mapping):
                raise TypeError("stages must be a mapping")
            required = {
                "resolution_path",
                "screening_resolution",
                "convergence_resolutions",
            }
            if set(stages_record) - (required | {"convergence_count"}) or not required.issubset(
                stages_record
            ):
                raise ValueError("stages contain missing or unknown fields")
            resolution_path = stages_record["resolution_path"]
            screening_resolution = stages_record["screening_resolution"]
            resolutions = stages_record["convergence_resolutions"]
            convergence_count = stages_record.get("convergence_count", 1)
            if not isinstance(resolution_path, str):
                raise TypeError("resolution_path must be a string")
            if isinstance(screening_resolution, bool) or not isinstance(
                screening_resolution, int
            ):
                raise TypeError("screening_resolution must be an integer")
            if not isinstance(resolutions, (list, tuple)) or any(
                isinstance(value, bool) or not isinstance(value, int) for value in resolutions
            ):
                raise TypeError("convergence_resolutions must be integers")
            if isinstance(convergence_count, bool) or not isinstance(convergence_count, int):
                raise TypeError("convergence_count must be an integer")
            stages = StageConfig(
                resolution_path,
                screening_resolution,
                tuple(resolutions),
                convergence_count,
            )

        return cls(
            study_id=study_id,
            base_case=dict(base_case),  # type: ignore[arg-type]
            parameter_axes=tuple(axes),
            explicit_parameters=tuple(explicit),
            constraints=tuple(constraints),
            ranking_metrics=tuple(ranking),
            stages=stages,
        )


@dataclass(frozen=True)
class StudyCase:
    study_id: str
    index: int
    stage: Literal["screening", "convergence"]
    parameters: Mapping[str, JSONValue]
    case: Mapping[str, JSONValue]
    fingerprint: str
    parent_fingerprint: str | None = None


@dataclass(frozen=True)
class RejectedCase:
    parameters: Mapping[str, JSONValue]
    reasons: tuple[str, ...]
    fingerprint: str


@dataclass(frozen=True)
class StudyPlan:
    study_id: str
    cases: tuple[StudyCase, ...] = field(default_factory=tuple)
    rejected: tuple[RejectedCase, ...] = field(default_factory=tuple)


def _validate_path(path: str) -> None:
    if not path or any(not part for part in path.split(".")):
        raise ValueError(f"invalid dotted path: {path!r}")


def _record_sequence(record: Mapping[str, object], field_name: str) -> Sequence[object]:
    value = record.get(field_name, ())
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{field_name} must be a sequence")
    return value


def _operand_from_record(value: object) -> FieldRef | JSONValue:
    if isinstance(value, Mapping) and set(value) == {"field"}:
        path = value["field"]
        if not isinstance(path, str):
            raise TypeError("constraint field references must be strings")
        return FieldRef(path)
    _validate_json(value)
    return deepcopy(value)  # type: ignore[return-value]


def _validate_parameter_map(parameters: Mapping[str, JSONValue]) -> None:
    for path, value in parameters.items():
        _validate_path(path)
        _validate_json(value)


def _get_path(record: Mapping[str, JSONValue], path: str) -> JSONValue:
    current: JSONValue = record  # type: ignore[assignment]
    for part in path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        elif isinstance(current, (list, tuple)) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            raise ValueError(f"field reference does not exist: {path}")
    return current


def _set_path(record: dict[str, JSONValue], path: str, value: JSONValue) -> None:
    parts = path.split(".")
    current: object = record
    for part in parts[:-1]:
        if isinstance(current, dict):
            child = current.get(part)
            if child is None:
                child = {}
                current[part] = child
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            child = current[int(part)]
        else:
            raise ValueError(f"cannot set {path}: {part} is not a container")
        if not isinstance(child, (dict, list)):
            raise ValueError(f"cannot set {path}: {part} is not a container")
        current = child
    final = parts[-1]
    if isinstance(current, dict):
        current[final] = deepcopy(value)
    elif isinstance(current, list) and final.isdigit() and int(final) < len(current):
        current[int(final)] = deepcopy(value)
    else:
        raise ValueError(f"cannot set {path}: final component is invalid")


def _operand_value(operand: FieldRef | JSONValue, case: Mapping[str, JSONValue]) -> JSONValue:
    return _get_path(case, operand.path) if isinstance(operand, FieldRef) else operand


def _constraint_reasons(config: StudyConfig, case: Mapping[str, JSONValue]) -> tuple[str, ...]:
    reasons: list[str] = []
    for constraint in config.constraints:
        left = _operand_value(constraint.left, case)
        right = _operand_value(constraint.right, case)
        try:
            valid = bool(_OPERATORS[constraint.operator](left, right))
        except (TypeError, ValueError) as error:
            raise ValueError(f"constraint {constraint.name!r} could not be evaluated") from error
        if not valid:
            reasons.append(constraint.name)
    return tuple(reasons)


def _parameter_sets(config: StudyConfig) -> Sequence[Mapping[str, JSONValue]]:
    if config.parameter_axes:
        return tuple(
            dict(zip((axis.path for axis in config.parameter_axes), values))
            for values in product(*(axis.values for axis in config.parameter_axes))
        )
    if config.explicit_parameters:
        return config.explicit_parameters
    return ({},)


def _expanded_case(
    config: StudyConfig, parameters: Mapping[str, JSONValue]
) -> dict[str, JSONValue]:
    case = deepcopy(dict(config.base_case))
    for path, value in parameters.items():
        _set_path(case, path, value)
    return case


def _case_fingerprint(
    config: StudyConfig,
    *,
    stage: str,
    case: Mapping[str, JSONValue],
    parent_fingerprint: str | None = None,
) -> str:
    return stable_fingerprint(
        {
            "schema_version": 1,
            "study_id": config.study_id,
            "stage": stage,
            "case": case,
            "parent_fingerprint": parent_fingerprint,
        }
    )


def generate_cases(config: StudyConfig) -> StudyPlan:
    """Expand a study deterministically, retaining filtered combinations."""

    cases: list[StudyCase] = []
    rejected: list[RejectedCase] = []
    seen: set[str] = set()
    for source_parameters in _parameter_sets(config):
        parameters = deepcopy(dict(source_parameters))
        _validate_parameter_map(parameters)
        case = _expanded_case(config, parameters)
        if config.stages is not None:
            _set_path(
                case,
                config.stages.resolution_path,
                config.stages.screening_resolution,
            )
        fingerprint = _case_fingerprint(config, stage="screening", case=case)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        reasons = _constraint_reasons(config, case)
        if reasons:
            rejected.append(
                RejectedCase(
                    parameters=parameters,
                    reasons=reasons,
                    fingerprint=fingerprint,
                )
            )
            continue
        cases.append(
            StudyCase(
                study_id=config.study_id,
                index=len(cases),
                stage="screening",
                parameters=parameters,
                case=case,
                fingerprint=fingerprint,
            )
        )
    return StudyPlan(config.study_id, tuple(cases), tuple(rejected))


def generate_convergence_cases(
    config: StudyConfig,
    selected: Sequence[StudyCase],
) -> tuple[StudyCase, ...]:
    """Expand selected screening cases across configured convergence levels."""

    if config.stages is None:
        raise ValueError("study does not define convergence stages")
    convergence: list[StudyCase] = []
    for parent in selected[: config.stages.convergence_count]:
        for resolution in config.stages.convergence_resolutions:
            case = deepcopy(dict(parent.case))
            _set_path(case, config.stages.resolution_path, resolution)
            fingerprint = _case_fingerprint(
                config,
                stage="convergence",
                case=case,
                parent_fingerprint=parent.fingerprint,
            )
            convergence.append(
                StudyCase(
                    study_id=config.study_id,
                    index=len(convergence),
                    stage="convergence",
                    parameters=deepcopy(dict(parent.parameters)),
                    case=case,
                    fingerprint=fingerprint,
                    parent_fingerprint=parent.fingerprint,
                )
            )
    return tuple(convergence)


def generate_convergence_plan(
    config: StudyConfig,
    selected: Sequence[StudyCase],
) -> StudyPlan:
    """Return convergence cases in the same plan shape accepted by ``run_study``."""

    return StudyPlan(config.study_id, generate_convergence_cases(config, selected))
