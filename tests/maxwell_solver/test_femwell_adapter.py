"""Contract tests for the frozen 1B through 2A driver adapters."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments.maxwell_solver.schema import load_case, validate_case
from experiments.maxwell_solver.validation.convergence import evaluate_gates


PROJECT_ROOT = Path(__file__).resolve().parents[2]
NOTES_ROOT = PROJECT_ROOT / "notes" / "07_photon_modes_waveguides_and_loss"


@pytest.mark.parametrize(
    ("case_id", "module_name"),
    [
        ("1b_slab_fem", "experiments.ch01_single_waveguide.slab.run_1b"),
        (
            "1c_rectangular",
            "experiments.ch01_single_waveguide.rectangular.run_1c",
        ),
        (
            "1d_triangular",
            "experiments.ch01_single_waveguide.triangular.run_1d",
        ),
        (
            "2a_uniform_pair",
            "experiments.ch02_two_waveguides.uniform_pair.run_2a",
        ),
    ],
)
def test_locked_adapter_mapping(case_id, module_name):
    from experiments.maxwell_solver.backends.femwell_2d import driver_for_case

    assert driver_for_case(case_id).__name__ == module_name


@pytest.mark.parametrize(
    "case_name",
    [
        "1b_slab_fem.json",
        "1c_rectangular.json",
        "1d_triangular.json",
        "2a_uniform_pair.json",
    ],
)
def test_locked_cases_validate_and_pin_their_accepted_parameter_file(case_name):
    from experiments.maxwell_solver.backends.femwell_2d import baseline_for_case

    case = load_case(PROJECT_ROOT / "cases" / case_name)
    baseline = baseline_for_case(case.case_id)

    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == case.solver[
        "accepted_parameter_sha256"
    ]


def test_materialization_uses_case_values_without_mutating_frozen_baseline():
    from experiments.maxwell_solver.backends.femwell_2d import (
        baseline_for_case,
        materialize_parameters,
    )

    case = load_case(PROJECT_ROOT / "cases" / "1c_rectangular.json")
    record = deepcopy(case.materialized_record())
    record["geometry"]["width"]["value"] = 0.7
    changed = validate_case(record)
    baseline = baseline_for_case(case.case_id)
    before = baseline.read_bytes()

    materialized = materialize_parameters(changed)

    assert materialized["geometry"]["width"]["value"] == 0.7
    assert materialized["geometry"]["height"]["value"] == 0.3
    assert materialized["source"]["jones_x"]["value"] == "1+0j"
    assert baseline.read_bytes() == before


def test_materialization_hashes_and_parses_one_baseline_byte_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.backends import femwell_2d

    case = load_case(PROJECT_ROOT / "cases" / "1b_slab_fem.json")
    source = femwell_2d.baseline_for_case(case.case_id)
    baseline = tmp_path / "baseline_parameters.json"
    original = source.read_bytes()
    baseline.write_bytes(original)
    forged = json.loads(original.decode("utf-8"))
    forged["experiment_id"] = "FORGED_AFTER_HASH"
    forged_bytes = (json.dumps(forged, indent=2) + "\n").encode("utf-8")
    monkeypatch.setitem(femwell_2d._BASELINES, case.case_id, baseline)
    real_read_bytes = Path.read_bytes
    swapped = False

    def swap_after_first_read(path: Path) -> bytes:
        nonlocal swapped
        data = real_read_bytes(path)
        if path == baseline and not swapped:
            swapped = True
            baseline.write_bytes(forged_bytes)
        return data

    monkeypatch.setattr(Path, "read_bytes", swap_after_first_read)

    materialized = femwell_2d.materialize_parameters(case)

    assert swapped
    assert materialized["experiment_id"] == "1B"
    assert baseline.read_bytes() == forged_bytes


def test_adapter_never_writes_windows_or_local_reference_tree(tmp_path):
    from experiments.maxwell_solver.backends.femwell_2d import solve

    case = load_case(PROJECT_ROOT / "cases" / "1c_rectangular.json")
    with pytest.raises(ValueError, match="read-only reference"):
        solve(case, Path("/mnt/d/Desktop/summer research/notes"), profile="test")
    with pytest.raises(ValueError, match="read-only reference"):
        solve(case, NOTES_ROOT / "assets" / "experiments", profile="test")


def test_adapter_publishes_portable_transient_driver_provenance(tmp_path):
    """Catch copied result records leaking host-specific adapter paths."""
    from experiments.maxwell_solver.backends.femwell_2d import solve

    case = load_case(PROJECT_ROOT / "cases" / "1b_slab_fem.json")
    output = tmp_path / "driver-output"
    output.mkdir()

    solve(case, output, profile="test")

    command = json.loads(
        (output / "1b_results.json").read_text(encoding="utf-8")
    )["command"]
    assert command == [
        "python",
        "run_1b.py",
        "--parameters",
        "<adapter-staging>/materialized-parameters.json",
        "--output-dir",
        "<adapter-staging>/driver-output",
        "--profile",
        "test",
    ]
    assert not any(part.startswith("/") for part in command)


def test_adapter_native_temporary_workspace_is_outside_frozen_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.backends import femwell_2d

    case = load_case(PROJECT_ROOT / "cases" / "1b_slab_fem.json")
    output = tmp_path / "driver-output"
    output.mkdir()
    real_driver = femwell_2d.driver_for_case(case.case_id)
    observed: list[Path] = []

    def run(parameter_path, driver_output, *, profile):
        observed.extend((Path(parameter_path), Path(driver_output)))
        return real_driver.run(parameter_path, driver_output, profile=profile)

    monkeypatch.setattr(
        femwell_2d,
        "driver_for_case",
        lambda _case_id: SimpleNamespace(__name__=real_driver.__name__, run=run),
    )

    result = femwell_2d.solve(case, output, profile="test")

    assert result.metadata["compatibility_staging"].startswith("external native")
    assert observed
    assert all(not path.resolve().is_relative_to(NOTES_ROOT) for path in observed)


def test_adapter_workspace_remains_bound_when_staging_directory_is_swapped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.maxwell_solver.backends import femwell_2d

    case = load_case(PROJECT_ROOT / "cases" / "1b_slab_fem.json")
    output = tmp_path / "driver-output"
    output.mkdir()
    preserved = tmp_path / "preserved-driver-output"
    real_driver = femwell_2d.driver_for_case(case.case_id)
    swapped = False

    def run(parameter_path, driver_output, *, profile):
        nonlocal swapped
        output.rename(preserved)
        output.mkdir()
        swapped = True
        return real_driver.run(parameter_path, driver_output, profile=profile)

    monkeypatch.setattr(
        femwell_2d,
        "driver_for_case",
        lambda _case_id: SimpleNamespace(__name__=real_driver.__name__, run=run),
    )

    result = femwell_2d.solve(case, output, profile="test")

    assert swapped
    assert tuple(output.iterdir()) == ()
    assert {path.name for path in preserved.iterdir()} == set(
        result.metadata["artifact_names"]
    )


@pytest.mark.parametrize(
    ("case_name", "experiment_id"),
    [
        ("1b_slab_fem.json", "1B"),
        ("1c_rectangular.json", "1C"),
        ("1d_triangular.json", "1D"),
        ("2a_uniform_pair.json", "2A"),
    ],
)
def test_test_profile_translates_artifacts_arrays_and_gates(
    tmp_path, case_name, experiment_id
):
    from experiments.maxwell_solver.backends.femwell_2d import solve

    case = load_case(PROJECT_ROOT / "cases" / case_name)
    output = tmp_path / "driver-output"
    output.mkdir()

    result = solve(case, output, profile="test")

    assert result.metadata["driver_status"] == "test"
    assert result.metadata["experiment_id"] == experiment_id
    assert result.metrics["eigenpair_residual"] < 1e-8
    assert evaluate_gates(result.metrics, case.acceptance).accepted
    assert result.metrics.get("power_w", 1.0) > 0.0
    assert result.arrays
    assert all(np.asarray(array).size for array in result.arrays.values())
    assert {path.name for path in output.iterdir()} == set(
        result.metadata["artifact_names"]
    )
    assert not (output / "materialized-parameters.json").exists()
    if experiment_id == "2A":
        assert result.metrics["kappa_per_um"] > 0.0
        assert result.metrics["length_full_transfer_um"] > 0.0
