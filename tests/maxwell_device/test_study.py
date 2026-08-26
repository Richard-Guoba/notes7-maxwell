from __future__ import annotations

from collections import OrderedDict

from experiments.maxwell_device.study import (
    Constraint,
    FieldRef,
    ParameterAxis,
    StageConfig,
    StudyConfig,
    generate_cases,
    generate_convergence_cases,
    generate_convergence_plan,
)


def _study(*, reversed_base: bool = False) -> StudyConfig:
    base_items = [
        ("case_id", "bend"),
        ("geometry", {"radius_um": 3.0, "width_um": 1.0}),
        ("solver", {"resolution": 16}),
    ]
    if reversed_base:
        base_items.reverse()
    return StudyConfig(
        study_id="bend-study",
        base_case=OrderedDict(base_items),
        parameter_axes=(
            ParameterAxis("geometry.radius_um", (2.0, 4.0)),
            ParameterAxis("geometry.width_um", (1.0, 3.0)),
        ),
        constraints=(
            Constraint(
                "radius_exceeds_width",
                FieldRef("geometry.radius_um"),
                "gt",
                FieldRef("geometry.width_um"),
            ),
        ),
        stages=StageConfig(
            resolution_path="solver.resolution",
            screening_resolution=8,
            convergence_resolutions=(12, 16),
            convergence_count=2,
        ),
    )


def test_cartesian_generation_is_deterministic_and_records_rejections() -> None:
    plan = generate_cases(_study())

    assert [dict(case.parameters) for case in plan.cases] == [
        {"geometry.radius_um": 2.0, "geometry.width_um": 1.0},
        {"geometry.radius_um": 4.0, "geometry.width_um": 1.0},
        {"geometry.radius_um": 4.0, "geometry.width_um": 3.0},
    ]
    assert plan.cases[0].case["solver"]["resolution"] == 8
    assert len(plan.rejected) == 1
    assert plan.rejected[0].reasons == ("radius_exceeds_width",)


def test_fingerprints_ignore_mapping_insertion_order() -> None:
    normal = generate_cases(_study())
    reordered = generate_cases(_study(reversed_base=True))

    assert [case.fingerprint for case in normal.cases] == [
        case.fingerprint for case in reordered.cases
    ]


def test_explicit_parameter_lists_preserve_order_and_remove_duplicates() -> None:
    config = StudyConfig(
        study_id="explicit",
        base_case={"geometry": {"radius_um": 3.0}},
        explicit_parameters=(
            {"geometry.radius_um": 5.0},
            {"geometry.radius_um": 4.0},
            {"geometry.radius_um": 5.0},
        ),
    )

    plan = generate_cases(config)

    assert [case.case["geometry"]["radius_um"] for case in plan.cases] == [5.0, 4.0]


def test_convergence_cases_are_distinct_and_reproducible() -> None:
    config = _study()
    selected = generate_cases(config).cases[:2]

    cases = generate_convergence_cases(config, selected)

    assert [case.case["solver"]["resolution"] for case in cases] == [
        12,
        16,
        12,
        16,
    ]
    assert len({case.fingerprint for case in cases}) == 4
    assert all(case.stage == "convergence" for case in cases)


def test_configuration_record_builds_the_typed_study_contract() -> None:
    config = StudyConfig.from_record(
        {
            "study_id": "configured-study",
            "base_case": {"geometry": {"radius_um": 3.0, "width_um": 1.0}},
            "parameter_axes": [
                {"path": "geometry.radius_um", "values": [2.0, 4.0]},
            ],
            "constraints": [
                {
                    "name": "wide_enough",
                    "left": {"field": "geometry.radius_um"},
                    "operator": "gt",
                    "right": {"field": "geometry.width_um"},
                }
            ],
            "ranking_metrics": [
                {"path": "loss_db", "goal": "minimize", "weight": 2.0},
            ],
        }
    )

    assert len(generate_cases(config).cases) == 2
    assert config.ranking_metrics[0].weight == 2.0


def test_convergence_plan_can_be_passed_directly_to_the_sweep_runner() -> None:
    config = _study()
    selected = generate_cases(config).cases[:1]

    plan = generate_convergence_plan(config, selected)

    assert plan.study_id == config.study_id
    assert plan.cases == generate_convergence_cases(config, selected)
