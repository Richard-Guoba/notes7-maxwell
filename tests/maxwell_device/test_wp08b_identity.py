from __future__ import annotations

from pathlib import Path
from types import ModuleType

import pytest

from experiments.maxwell_device.case import load_case
try:
    from experiments.maxwell_device import qualification
except ImportError:
    qualification: ModuleType | None = None


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_PATH = PROJECT_ROOT / "cases/device/wp08-smooth-s-bend-screening.json"
SOURCE_IDENTITY = {
    "producer_schema_version": 2,
    "git_commit": "a" * 40,
    "git_clean": True,
    "solver_source_digest": "b" * 64,
}


def _fixed_base():
    case = load_case(CASE_PATH)
    return case.model_copy(
        update={
            "boundaries": case.boundaries.model_copy(
                update={"cell_size_um": (30.0, 8.0)}
            )
        }
    )


def test_convergence_allows_only_resolution_and_pins_one_parent() -> None:
    base = _fixed_base()
    levels = [
        base.model_copy(
            update={"solver": base.solver.model_copy(update={"resolution": resolution})}
        )
        for resolution in (10, 14, 18)
    ]

    audit = qualification.validate_convergence_lineage(levels, SOURCE_IDENTITY)

    assert audit["resolutions"] == [10, 14, 18]
    assert audit["changed_paths"] == ["solver.resolution"]
    assert len({item["run_fingerprint"] for item in audit["runs"]}) == 3
    assert len({item["parent_fingerprint"] for item in audit["runs"]}) == 1
    assert {item["source_identity"] for item in audit["runs"]} == {
        qualification.canonical_json(SOURCE_IDENTITY)
    }


@pytest.mark.parametrize(
    ("field", "message"),
    (("source", "source.transverse_span_um"), ("cell", "boundaries.cell_size_um")),
)
def test_convergence_rejects_source_or_cell_change(field: str, message: str) -> None:
    base = _fixed_base()
    if field == "source":
        changed = base.model_copy(
            update={
                "source": base.source.model_copy(update={"transverse_span_um": 2.1}),
                "solver": base.solver.model_copy(update={"resolution": 14}),
            }
        )
    else:
        changed = base.model_copy(
            update={
                "boundaries": base.boundaries.model_copy(
                    update={"cell_size_um": (30.5, 8.0)}
                ),
                "solver": base.solver.model_copy(update={"resolution": 14}),
            }
        )

    with pytest.raises(ValueError, match=message):
        qualification.validate_convergence_lineage([base, changed], SOURCE_IDENTITY)


@pytest.mark.parametrize(
    ("factor", "boundary_changes", "expected_paths"),
    (
        (
            "pml",
            {"pml_um": 1.25, "cell_size_um": (30.5, 8.5)},
            ["boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.pml_um"],
        ),
        (
            "padding",
            {"padding_um": 1.75, "cell_size_um": (30.5, 8.5)},
            ["boundaries.cell_size_um[0]", "boundaries.cell_size_um[1]", "boundaries.padding_um"],
        ),
    ),
)
def test_boundary_sensitivity_allows_factor_and_dependent_cell(
    factor: str, boundary_changes: dict[str, object], expected_paths: list[str]
) -> None:
    base = _fixed_base()
    variant = base.model_copy(
        update={"boundaries": base.boundaries.model_copy(update=boundary_changes)}
    )

    audit = qualification.validate_sensitivity_variant(
        base, variant, factor, SOURCE_IDENTITY
    )

    assert audit["parent_fingerprint"] != audit["run_fingerprint"]
    assert audit["changed_parameter"] == factor
    assert audit["changed_paths"] == expected_paths
    assert audit["source_identity_unchanged"] is True


def test_port_sensitivity_changes_only_monitor_planes() -> None:
    base = _fixed_base()
    variant = base.model_copy(
        update={
            "solver": base.solver.model_copy(
                update={"monitor_displacements_um": {"in": 0.5, "out": 0.5}}
            )
        }
    )

    audit = qualification.validate_sensitivity_variant(
        base, variant, "port", SOURCE_IDENTITY
    )

    assert audit["changed_paths"] == [
        "solver.monitor_displacements_um.in",
        "solver.monitor_displacements_um.out",
    ]
    assert audit["unchanged_parent_case_id"] == base.case_id


def test_sensitivity_rejects_mixed_factor_changes() -> None:
    base = _fixed_base()
    variant = base.model_copy(
        update={
            "boundaries": base.boundaries.model_copy(
                update={"pml_um": 1.25, "cell_size_um": (30.5, 8.5)}
            ),
            "source": base.source.model_copy(update={"transverse_span_um": 2.1}),
        }
    )

    with pytest.raises(ValueError, match="source.transverse_span_um"):
        qualification.validate_sensitivity_variant(
            base, variant, "pml", SOURCE_IDENTITY
        )


def test_sensitivity_rejects_incorrect_dependent_cell_change() -> None:
    base = _fixed_base()
    variant = base.model_copy(
        update={
            "boundaries": base.boundaries.model_copy(
                update={"pml_um": 1.25, "cell_size_um": (31.0, 8.5)}
            )
        }
    )

    with pytest.raises(ValueError, match="dependent cell-size change"):
        qualification.validate_sensitivity_variant(
            base, variant, "pml", SOURCE_IDENTITY
        )


def _passing_metrics() -> dict[str, object]:
    return {
        "power_balance_residual": 0.01,
        "total_transmission": 0.98,
        "field_decay_ratio": 0.0005,
        "mode_purity": 0.97,
        "mode_purity_usable": True,
        "power_overshoot": 0.0,
        "nonnegative_reflection_accepted": True,
        "nonnegative_output_fluxes_accepted": True,
    }


def test_qualification_gates_accept_literal_passing_record() -> None:
    assert qualification.qualification_failures(
        _passing_metrics(),
        per_output_purities={"upper": 0.96, "lower": 0.95},
        per_output_usability={"upper": True, "lower": True},
        imbalance=0.01,
        drift=0.015,
    ) == ()


@pytest.mark.parametrize(
    ("mutation", "message"),
    (
        ({"power_balance_residual": -0.021}, "power residual"),
        ({"total_transmission": 1.001, "power_overshoot": 0.001}, "incident power"),
        ({"field_decay_ratio": 0.0011}, "field decay"),
        ({"mode_purity": 0.949}, "aggregate mode purity"),
        ({"mode_purity": 1.001, "mode_purity_usable": False}, "aggregate mode purity"),
        ({"nonnegative_output_fluxes_accepted": False}, "negative output flux"),
    ),
)
def test_qualification_gates_fail_closed_for_each_metric(
    mutation: dict[str, object], message: str
) -> None:
    metrics = {**_passing_metrics(), **mutation}
    assert any(
        message in failure
        for failure in qualification.qualification_failures(metrics)
    )


def test_y_output_purity_imbalance_and_drift_gate_separately() -> None:
    failures = qualification.qualification_failures(
        _passing_metrics(),
        per_output_purities={"upper": 0.97, "lower": 0.94},
        per_output_usability={"upper": True, "lower": True},
        imbalance=0.021,
        drift=0.021,
    )
    assert failures == (
        "output lower mode purity is below 0.95",
        "symmetric output imbalance exceeds 0.02",
        "R14-to-R18 transmission drift exceeds 0.02",
    )
