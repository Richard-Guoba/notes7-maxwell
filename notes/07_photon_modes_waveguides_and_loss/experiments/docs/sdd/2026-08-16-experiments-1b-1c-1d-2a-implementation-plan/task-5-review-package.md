# Task 5 Review Package

Base: six task files absent
Head: current after Task 5

```diff
diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/convergence.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/convergence.py
+"""Shared numerical acceptance decisions for the Notes 7 experiments."""
+
+from __future__ import annotations
+
+from dataclasses import dataclass
+import math
+from typing import Sequence
+
+
+MESH_NEFF_DRIFT_THRESHOLD = 1e-3
+DOMAIN_NEFF_DRIFT_THRESHOLD = 1e-3
+POWER_ERROR_THRESHOLD = 1e-6
+EIGENPAIR_RESIDUAL_THRESHOLD = 1e-8
+TRACKED_OVERLAP_THRESHOLD = 0.80
+PROBABILITY_CLOSURE_THRESHOLD = 1e-3
+
+
+class ConvergenceError(RuntimeError):
+    """Report every failed scientific acceptance gate."""
+
+
+@dataclass(frozen=True)
+class GateDecision:
+    name: str
+    value: float
+    operator: str
+    threshold: float
+    passed: bool
+
+
+def _finite_complex_sequence(
+    values: Sequence[complex], label: str, *, minimum_length: int
+) -> tuple[complex, ...]:
+    result = tuple(complex(value) for value in values)
+    if len(result) < minimum_length:
+        raise ValueError(f"{label} must contain at least {minimum_length} values")
+    if not all(math.isfinite(value.real) and math.isfinite(value.imag) for value in result):
+        raise ValueError(f"{label} must contain only finite values")
+    return result
+
+
+def _finite_error_sequence(values: Sequence[float], label: str) -> tuple[float, ...]:
+    result = tuple(float(value) for value in values)
+    if not result:
+        raise ValueError(f"{label} must not be empty")
+    if not all(math.isfinite(value) and value >= 0.0 for value in result):
+        raise ValueError(f"{label} must contain finite nonnegative values")
+    return result
+
+
+def _finite_overlap_sequence(values: Sequence[float]) -> tuple[float, ...]:
+    result = tuple(float(value) for value in values)
+    if not result:
+        raise ValueError("tracked_overlaps must not be empty")
+    if not all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in result):
+        raise ValueError("tracked_overlaps must contain finite values in [0, 1]")
+    return result
+
+
+def _strictly_below(value: float, threshold: float) -> bool:
+    """Apply the approved literal strict inequality."""
+    return value < threshold
+
+
+def _less_than_decision(name: str, value: float, threshold: float) -> GateDecision:
+    return GateDecision(name, float(value), "<", threshold, _strictly_below(value, threshold))
+
+
+def evaluate_convergence(
+    *,
+    mesh_neff: Sequence[complex],
+    domain_neff: Sequence[complex],
+    power_errors: Sequence[float],
+    residuals: Sequence[float],
+    tracked_overlaps: Sequence[float],
+    closure_errors: Sequence[float],
+) -> Sequence[GateDecision]:
+    """Evaluate the six shared gates without weakening strict thresholds."""
+    mesh = _finite_complex_sequence(mesh_neff, "mesh_neff", minimum_length=2)
+    domain = _finite_complex_sequence(domain_neff, "domain_neff", minimum_length=2)
+    powers = _finite_error_sequence(power_errors, "power_errors")
+    eigenpair_residuals = _finite_error_sequence(residuals, "residuals")
+    overlaps = _finite_overlap_sequence(tracked_overlaps)
+    closures = _finite_error_sequence(closure_errors, "closure_errors")
+
+    mesh_drift = abs(mesh[-1] - mesh[-2])
+    domain_drift = abs(domain[-1] - domain[-2])
+    minimum_overlap = min(overlaps)
+    return (
+        _less_than_decision(
+            "mesh_neff_drift", mesh_drift, MESH_NEFF_DRIFT_THRESHOLD
+        ),
+        _less_than_decision(
+            "domain_neff_drift", domain_drift, DOMAIN_NEFF_DRIFT_THRESHOLD
+        ),
+        _less_than_decision("power_error", max(powers), POWER_ERROR_THRESHOLD),
+        _less_than_decision(
+            "eigenpair_residual", max(eigenpair_residuals), EIGENPAIR_RESIDUAL_THRESHOLD
+        ),
+        GateDecision(
+            "tracked_overlap",
+            minimum_overlap,
+            ">=",
+            TRACKED_OVERLAP_THRESHOLD,
+            minimum_overlap >= TRACKED_OVERLAP_THRESHOLD,
+        ),
+        _less_than_decision(
+            "probability_closure_error",
+            max(closures),
+            PROBABILITY_CLOSURE_THRESHOLD,
+        ),
+    )
+
+
+def require_all_gates(decisions: Sequence[GateDecision]) -> None:
+    """Raise once with the name and value of every failed decision."""
+    failures = tuple(decision for decision in decisions if not decision.passed)
+    if failures:
+        details = "; ".join(
+            f"{decision.name}: {decision.value:.17g} "
+            f"{decision.operator} {decision.threshold:.17g}"
+            for decision in failures
+        )
+        raise ConvergenceError(f"Convergence gates failed: {details}")
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/experiment_plots.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/experiment_plots.py
+"""Headless, metadata-bearing plots shared by the Notes 7 experiments."""
+
+from __future__ import annotations
+
+from pathlib import Path
+from typing import Any, Mapping, Sequence
+
+import matplotlib
+
+matplotlib.use("Agg")
+import matplotlib.pyplot as plt
+import numpy as np
+
+from experiments.common.experiment_artifacts import _validated_output_path
+
+
+def _finite_array(values: Any, label: str) -> np.ndarray:
+    array = np.asarray(values)
+    if array.dtype.kind not in "biufc" or not np.all(np.isfinite(array)):
+        raise ValueError(f"{label} must contain only finite numeric values")
+    return array
+
+
+def _real_array(values: Any, label: str) -> np.ndarray:
+    array = _finite_array(values, label)
+    if np.iscomplexobj(array) and np.any(array.imag != 0):
+        raise ValueError(f"{label} must be real")
+    return np.asarray(array.real, dtype=float)
+
+
+def _boundary_xy(boundary: Any) -> tuple[np.ndarray, np.ndarray]:
+    coordinates = (
+        np.asarray(boundary.exterior.coords)
+        if hasattr(boundary, "exterior")
+        else np.asarray(boundary)
+    )
+    if coordinates.ndim != 2 or coordinates.shape[1] != 2 or len(coordinates) < 2:
+        raise ValueError("boundaries must provide at least two x/y coordinates")
+    coordinates = _finite_array(coordinates, "boundary")
+    return coordinates[:, 0], coordinates[:, 1]
+
+
+def _save(fig, output_path: Path, caption: str) -> None:
+    if not isinstance(caption, str) or not caption:
+        raise ValueError("caption must be a nonempty string")
+    output = _validated_output_path(output_path, ".png")
+    fig.suptitle(caption)
+    fig.savefig(
+        output,
+        dpi=140,
+        bbox_inches="tight",
+        metadata={"Description": caption},
+    )
+    plt.close(fig)
+
+
+def plot_geometry(cores, domain, materials, output_path: Path, caption: str) -> None:
+    """Plot the domain, named material cores, and their declared labels."""
+    if not isinstance(cores, Mapping) or not cores:
+        raise ValueError("cores must be a nonempty mapping")
+    if not isinstance(materials, Mapping):
+        raise ValueError("materials must be a mapping")
+    fig, axis = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
+    domain_x, domain_y = _boundary_xy(domain)
+    axis.plot(domain_x, domain_y, color="black", linewidth=1.5, label="domain")
+    colors = plt.get_cmap("tab10")
+    for index, (name, core) in enumerate(cores.items()):
+        x_values, y_values = _boundary_xy(core)
+        material = materials.get(name, name)
+        axis.fill(
+            x_values,
+            y_values,
+            color=colors(index % 10),
+            alpha=0.55,
+            label=f"{name}: {material}",
+        )
+    axis.set_aspect("equal", adjustable="box")
+    axis.set_xlabel("x (µm)")
+    axis.set_ylabel("y (µm)")
+    axis.legend(loc="best")
+    _save(fig, output_path, caption)
+
+
+def _grid_axes(grid) -> tuple[np.ndarray, np.ndarray]:
+    if isinstance(grid, Mapping):
+        x_values = grid["x"]
+        y_values = grid["y"]
+    else:
+        x_values, y_values = grid
+    x_axis = _finite_array(x_values, "grid x").reshape(-1)
+    y_axis = _finite_array(y_values, "grid y").reshape(-1)
+    if len(x_axis) < 2 or len(y_axis) < 2:
+        raise ValueError("grid axes must contain at least two points")
+    return x_axis, y_axis
+
+
+def plot_mode_components(grid, mode, boundaries, output_path: Path, caption: str) -> None:
+    """Plot signed real components, retaining phase panels for complex fields."""
+    if not isinstance(mode, Mapping) or not mode:
+        raise ValueError("mode must be a nonempty component mapping")
+    x_axis, y_axis = _grid_axes(grid)
+    panels = []
+    for name, values in mode.items():
+        field = _finite_array(values, f"mode component {name}")
+        if field.shape != (len(y_axis), len(x_axis)):
+            raise ValueError(
+                f"mode component {name!r} must have shape {(len(y_axis), len(x_axis))}"
+            )
+        panels.append((f"Re({name})", field.real, "RdBu_r"))
+        if np.iscomplexobj(field) and np.any(field.imag != 0):
+            panels.append((f"phase({name})", np.angle(field), "twilight"))
+    columns = min(3, len(panels))
+    rows = int(np.ceil(len(panels) / columns))
+    fig, axes = plt.subplots(
+        rows,
+        columns,
+        figsize=(4.1 * columns, 3.3 * rows),
+        squeeze=False,
+        constrained_layout=True,
+    )
+    boundary_values = tuple(
+        boundaries.values() if isinstance(boundaries, Mapping) else boundaries
+    )
+    for axis, (title, values, color_map) in zip(axes.flat, panels):
+        image = axis.pcolormesh(x_axis, y_axis, values, shading="auto", cmap=color_map)
+        for boundary in boundary_values:
+            boundary_x, boundary_y = _boundary_xy(boundary)
+            axis.plot(boundary_x, boundary_y, color="black", linewidth=0.7)
+        axis.set_title(title)
+        axis.set_aspect("equal", adjustable="box")
+        axis.set_xlabel("x (µm)")
+        axis.set_ylabel("y (µm)")
+        fig.colorbar(image, ax=axis)
+    for axis in axes.flat[len(panels) :]:
+        axis.set_visible(False)
+    _save(fig, output_path, caption)
+
+
+def plot_projection(labels, amplitudes, ledger, output_path: Path, caption: str) -> None:
+    """Plot complex modal probabilities and the complete probability ledger."""
+    names = tuple(str(label) for label in labels)
+    values = _finite_array(amplitudes, "amplitudes").reshape(-1)
+    if not names or len(names) != len(values):
+        raise ValueError("labels and amplitudes must have equal nonzero length")
+    if not isinstance(ledger, Mapping) or not ledger:
+        raise ValueError("ledger must be a nonempty mapping")
+    ledger_names = tuple(str(name) for name in ledger)
+    ledger_values = _real_array(tuple(ledger.values()), "ledger")
+    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), constrained_layout=True)
+    axes[0].bar(names, np.abs(values) ** 2, color="#31688e")
+    axes[0].set_ylabel("probability |a|²")
+    phase_axis = axes[0].twinx()
+    phase_axis.plot(names, np.angle(values), "o", color="#d1495b")
+    phase_axis.set_ylabel("phase (rad)")
+    axes[0].set_title("Complex modal projection")
+    axes[1].bar(ledger_names, ledger_values, color="#35b779")
+    axes[1].tick_params(axis="x", rotation=25)
+    axes[1].set_ylabel("probability / error")
+    axes[1].set_title("Channel ledger")
+    _save(fig, output_path, caption)
+
+
+def plot_sweep(
+    x,
+    series,
+    xlabel: str,
+    ylabel: str,
+    output_path: Path,
+    caption: str,
+) -> None:
+    """Plot one or more finite sweep series against a shared coordinate."""
+    x_values = _finite_array(x, "sweep x").reshape(-1)
+    if not isinstance(series, Mapping) or not series or not len(x_values):
+        raise ValueError("series and x must be nonempty")
+    fig, axis = plt.subplots(figsize=(6.4, 4.4), constrained_layout=True)
+    for name, values in series.items():
+        y_values = _finite_array(values, f"sweep series {name}").reshape(-1)
+        if len(y_values) != len(x_values):
+            raise ValueError(f"sweep series {name!r} does not match x")
+        axis.plot(x_values, y_values, marker="o", label=str(name))
+    axis.set_xlabel(str(xlabel))
+    axis.set_ylabel(str(ylabel))
+    axis.grid(alpha=0.25)
+    axis.legend(loc="best")
+    _save(fig, output_path, caption)
+
+
+def plot_convergence(levels, metrics, thresholds, output_path: Path, caption: str) -> None:
+    """Plot convergence metrics and their named strict thresholds."""
+    level_names = tuple(str(level) for level in levels)
+    if not level_names or not isinstance(metrics, Mapping) or not metrics:
+        raise ValueError("levels and metrics must be nonempty")
+    if not isinstance(thresholds, Mapping):
+        raise ValueError("thresholds must be a mapping")
+    x_values = np.arange(len(level_names))
+    fig, axis = plt.subplots(figsize=(7.0, 4.8), constrained_layout=True)
+    all_positive = True
+    for name, values in metrics.items():
+        metric = _real_array(values, f"convergence metric {name}").reshape(-1)
+        if len(metric) != len(level_names):
+            raise ValueError(f"convergence metric {name!r} does not match levels")
+        all_positive = all_positive and bool(np.all(metric > 0))
+        axis.plot(x_values, metric, marker="o", label=str(name))
+        if name in thresholds:
+            threshold = float(thresholds[name])
+            if not np.isfinite(threshold) or threshold <= 0:
+                raise ValueError(f"threshold {name!r} must be finite and positive")
+            axis.axhline(threshold, linestyle="--", linewidth=1.0, label=f"{name} threshold")
+    axis.set_xticks(x_values, level_names)
+    axis.set_ylabel("error / drift")
+    if all_positive:
+        axis.set_yscale("log")
+    axis.grid(alpha=0.25)
+    axis.legend(loc="best")
+    _save(fig, output_path, caption)
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/experiment_artifacts.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/experiment_artifacts.py
+"""Deterministic experiment serialization and rollback-safe publication."""
+
+from __future__ import annotations
+
+from contextlib import contextmanager
+from datetime import datetime, timezone
+import hashlib
+import json
+import math
+import os
+from pathlib import Path
+import re
+import stat
+import tempfile
+from typing import Any, Iterator, Mapping, Sequence
+
+import numpy as np
+
+from experiments.common.paths import ASSETS_ROOT, NOTES_ROOT, require_within_notes
+
+
+RESULT_SCHEMA_VERSION = 1
+RESULT_STATUSES = frozenset({"accepted", "test"})
+RESULT_MEMBERS = frozenset(
+    {
+        "schema_version",
+        "experiment_id",
+        "status",
+        "generated_at_utc",
+        "command",
+        "input_parameter_file_sha256",
+        "scientific_parameter_sha256",
+        "versions",
+        "inputs",
+        "modes",
+        "source",
+        "projections",
+        "sweeps",
+        "convergence",
+        "acceptance",
+        "limitations",
+        "artifacts",
+    }
+)
+_ARTIFACT_SUFFIXES = frozenset({".json", ".npz", ".png", ".msh"})
+_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")
+_REPARSE_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
+
+
+class ArtifactValidationError(ValueError):
+    """Report a malformed, unsafe, or incomplete artifact inventory."""
+
+
+def _has_reparse_attribute(path: Path) -> bool:
+    try:
+        attributes = path.stat(follow_symlinks=False).st_file_attributes
+    except (AttributeError, FileNotFoundError):
+        return False
+    return bool(attributes & _REPARSE_ATTRIBUTE)
+
+
+def _assert_not_reparse(path: Path) -> None:
+    if (
+        path.is_symlink()
+        or getattr(path, "is_junction", lambda: False)()
+        or _has_reparse_attribute(path)
+    ):
+        raise ValueError(f"Artifact path contains a reparse point: {path}")
+
+
+def _validated_notes_path(path: Path) -> Path:
+    raw = Path(path)
+    if not raw.is_absolute():
+        raw = Path.cwd() / raw
+    raw = raw.absolute()
+    notes_root = NOTES_ROOT.resolve()
+    current = raw
+    while True:
+        _assert_not_reparse(current)
+        if current == notes_root:
+            break
+        parent = current.parent
+        if parent == current:
+            break
+        current = parent
+    return require_within_notes(raw)
+
+
+def _validated_output_path(path: Path, suffix: str) -> Path:
+    output = _validated_notes_path(path)
+    if output.suffix.lower() != suffix:
+        raise ValueError(f"Output path must end in {suffix}: {output}")
+    if not output.parent.is_dir():
+        raise ValueError(f"Output directory does not exist: {output.parent}")
+    return output
+
+
+def complex_json(value: complex) -> dict[str, float]:
+    """Encode one finite complex scalar using the approved JSON shape."""
+    scalar = complex(value)
+    if not math.isfinite(scalar.real) or not math.isfinite(scalar.imag):
+        raise ValueError("complex JSON values must be finite")
+    return {"real": float(scalar.real), "imag": float(scalar.imag)}
+
+
+def _json_ready(value: Any) -> Any:
+    if isinstance(value, np.generic):
+        return _json_ready(value.item())
+    if isinstance(value, np.ndarray):
+        return _json_ready(value.tolist())
+    if isinstance(value, complex):
+        return complex_json(value)
+    if isinstance(value, Mapping):
+        normalized = {}
+        for key, member in value.items():
+            if not isinstance(key, str):
+                raise TypeError("JSON mapping keys must be strings")
+            normalized[key] = _json_ready(member)
+        return normalized
+    if isinstance(value, (list, tuple)):
+        return [_json_ready(member) for member in value]
+    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
+        return value
+    if isinstance(value, float):
+        if not math.isfinite(value):
+            raise ValueError("JSON numeric values must be finite")
+        return value
+    raise TypeError(f"Unsupported JSON value type: {type(value).__name__}")
+
+
+def canonical_scientific_parameter_hash(record: Mapping[str, Any]) -> str:
+    """Hash canonical parameter JSON while excluding only top-level ``status``."""
+    if not isinstance(record, Mapping):
+        raise TypeError("scientific parameter record must be a mapping")
+    scientific = _json_ready({key: value for key, value in record.items() if key != "status"})
+    canonical = json.dumps(
+        scientific,
+        ensure_ascii=False,
+        allow_nan=False,
+        sort_keys=True,
+        separators=(",", ":"),
+    ).encode("utf-8")
+    return hashlib.sha256(canonical).hexdigest()
+
+
+def _require_utc_timestamp(value: Any) -> None:
+    if not isinstance(value, str) or not value:
+        raise ValueError("generated_at_utc must be a nonempty ISO-8601 string")
+    try:
+        parsed = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
+    except ValueError as error:
+        raise ValueError("generated_at_utc must be a valid ISO-8601 timestamp") from error
+    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
+        raise ValueError("generated_at_utc must include the UTC offset")
+
+
+def _validate_versions(value: Any) -> None:
+    if not isinstance(value, Mapping) or not value:
+        raise ValueError("versions must be a nonempty mapping")
+    for name, version in value.items():
+        if not isinstance(name, str) or not name:
+            raise ValueError("version names must be nonempty strings")
+        if isinstance(version, Mapping):
+            _validate_versions(version)
+        elif not isinstance(version, str) or not version:
+            raise ValueError("dependency versions must be nonempty strings")
+
+
+def _validate_result_record(
+    record: Mapping[str, Any], *, require_accepted: bool = False
+) -> None:
+    actual = set(record)
+    if actual != RESULT_MEMBERS:
+        missing = sorted(RESULT_MEMBERS - actual)
+        extra = sorted(actual - RESULT_MEMBERS)
+        raise ValueError(f"results JSON members differ: missing={missing}, extra={extra}")
+    if record["schema_version"] != RESULT_SCHEMA_VERSION:
+        raise ValueError(f"schema_version must be {RESULT_SCHEMA_VERSION}")
+    if record["status"] not in RESULT_STATUSES:
+        raise ValueError(f"result status must be one of {sorted(RESULT_STATUSES)}")
+    if require_accepted and record["status"] != "accepted":
+        raise ValueError("published result status must be 'accepted'")
+    if not isinstance(record["experiment_id"], str) or not record["experiment_id"]:
+        raise ValueError("experiment_id must be a nonempty string")
+    _require_utc_timestamp(record["generated_at_utc"])
+    command = record["command"]
+    if isinstance(command, str):
+        valid_command = bool(command)
+    else:
+        valid_command = (
+            isinstance(command, list)
+            and bool(command)
+            and all(isinstance(part, str) and part for part in command)
+        )
+    if not valid_command:
+        raise ValueError("command must be a nonempty string or list of nonempty strings")
+    for name in ("input_parameter_file_sha256", "scientific_parameter_sha256"):
+        if not isinstance(record[name], str) or _SHA256.fullmatch(record[name]) is None:
+            raise ValueError(f"{name} must be a SHA-256 hexadecimal digest")
+    _validate_versions(record["versions"])
+    for name in ("inputs", "source", "sweeps", "artifacts"):
+        if not isinstance(record[name], Mapping):
+            raise ValueError(f"{name} must be a mapping")
+    for name in ("modes", "projections", "convergence", "acceptance", "limitations"):
+        if not isinstance(record[name], list):
+            raise ValueError(f"{name} must be a list")
+
+
+def write_results_json(record: Mapping[str, Any], output_path: Path) -> None:
+    """Validate and write deterministic UTF-8 results JSON."""
+    if not isinstance(record, Mapping):
+        raise TypeError("results record must be a mapping")
+    normalized = _json_ready(record)
+    _validate_result_record(normalized)
+    output = _validated_output_path(output_path, ".json")
+    encoded = json.dumps(
+        normalized,
+        ensure_ascii=False,
+        allow_nan=False,
+        indent=2,
+        sort_keys=True,
+    ) + "\n"
+    output.write_text(encoded, encoding="utf-8", newline="\n")
+
+
+def write_complex_npz(arrays: Mapping[str, np.ndarray], output_path: Path) -> None:
+    """Write each finite array as an explicit named real/imaginary pair."""
+    if not isinstance(arrays, Mapping) or not arrays:
+        raise ValueError("arrays must be a nonempty mapping")
+    payload: dict[str, np.ndarray] = {}
+    for name, values in arrays.items():
+        if (
+            not isinstance(name, str)
+            or not name
+            or name.endswith("_real")
+            or name.endswith("_imag")
+        ):
+            raise ValueError("array names must be nonempty and must not end in _real or _imag")
+        array = np.asarray(values)
+        if array.dtype.kind not in "biufc":
+            raise ValueError(f"array {name!r} must be numeric")
+        if not np.all(np.isfinite(array)):
+            raise ValueError(f"array {name!r} must contain only finite values")
+        payload[f"{name}_real"] = np.asarray(array.real)
+        payload[f"{name}_imag"] = np.asarray(array.imag)
+    output = _validated_output_path(output_path, ".npz")
+    np.savez(output, **payload)
+
+
+def _strict_json_load(path: Path) -> Any:
+    def reject_constant(value: str):
+        raise ValueError(f"non-finite JSON constant: {value}")
+
+    with path.open("r", encoding="utf-8") as handle:
+        return json.load(handle, parse_constant=reject_constant)
+
+
+def _validate_json(path: Path, *, require_accepted: bool = False) -> None:
+    record = _strict_json_load(path)
+    if not isinstance(record, Mapping):
+        raise ValueError("results JSON must contain an object")
+    normalized = _json_ready(record)
+    _validate_result_record(normalized, require_accepted=require_accepted)
+
+
+def _validate_npz(path: Path) -> None:
+    with np.load(path, allow_pickle=False) as archive:
+        names = set(archive.files)
+        if not names:
+            raise ValueError("NPZ archive must not be empty")
+        bases: set[str] = set()
+        for name in names:
+            if name.endswith("_real"):
+                bases.add(name[: -len("_real")])
+            elif name.endswith("_imag"):
+                bases.add(name[: -len("_imag")])
+            else:
+                raise ValueError(f"NPZ member lacks _real/_imag suffix: {name}")
+        if not bases or any(
+            not base or {f"{base}_real", f"{base}_imag"} - names for base in bases
+        ):
+            raise ValueError("NPZ archive must contain complete named real/imaginary pairs")
+        for base in bases:
+            real = archive[f"{base}_real"]
+            imaginary = archive[f"{base}_imag"]
+            if real.shape != imaginary.shape:
+                raise ValueError(f"NPZ pair {base!r} has mismatched shapes")
+            if real.dtype.kind not in "biufc" or imaginary.dtype.kind not in "biufc":
+                raise ValueError(f"NPZ pair {base!r} must be numeric")
+            if not np.all(np.isfinite(real)) or not np.all(np.isfinite(imaginary)):
+                raise ValueError(f"NPZ pair {base!r} must be finite")
+
+
+def _validate_png(path: Path) -> None:
+    from PIL import Image
+
+    with Image.open(path) as image:
+        image.verify()
+    with Image.open(path) as image:
+        image.load()
+        if image.format != "PNG" or image.width <= 0 or image.height <= 0:
+            raise ValueError("PNG must have nonzero dimensions")
+        description = image.info.get("Description")
+        if not isinstance(description, str) or not description:
+            raise ValueError("PNG must contain nonempty Description metadata")
+
+
+def _validate_msh(path: Path) -> None:
+    from contextlib import redirect_stderr, redirect_stdout
+    import io
+    import meshio
+
+    try:
+        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
+            mesh = meshio.read(path)
+    except SystemExit as error:
+        raise ValueError("meshio could not reopen the MSH file") from error
+    if len(mesh.points) == 0 or not mesh.cells or not any(len(block.data) for block in mesh.cells):
+        raise ValueError("MSH must contain points and cells")
+    if not np.all(np.isfinite(mesh.points)):
+        raise ValueError("MSH points must be finite")
+
+
+def _validated_required_names(required_names: Sequence[str]) -> tuple[str, ...]:
+    names = tuple(required_names)
+    if not names:
+        raise ValueError("required_names must not be empty")
+    if len(set(names)) != len(names):
+        raise ValueError("required_names must be unique")
+    for name in names:
+        candidate = Path(name)
+        if (
+            not isinstance(name, str)
+            or not name
+            or candidate.name != name
+            or candidate.is_absolute()
+            or name in {".", ".."}
+            or candidate.suffix.lower() not in _ARTIFACT_SUFFIXES
+        ):
+            raise ValueError(f"invalid required artifact name: {name!r}")
+    return names
+
+
+def validate_artifact_inventory(
+    directory: Path,
+    required_names: Sequence[str],
+    *,
+    _require_accepted: bool = False,
+) -> None:
+    """Require the exact named material artifacts and reopen every real format."""
+    root = _validated_notes_path(directory)
+    if not root.is_dir():
+        raise ArtifactValidationError(f"Artifact directory does not exist: {root}")
+    require_accepted = (
+        _require_accepted or root.is_relative_to(ASSETS_ROOT.resolve())
+    )
+    names = _validated_required_names(required_names)
+    required = set(names)
+    unexpected_artifacts = []
+    for entry in root.iterdir():
+        _assert_not_reparse(entry)
+        if entry.is_file() and entry.suffix.lower() in _ARTIFACT_SUFFIXES and entry.name not in required:
+            unexpected_artifacts.append(entry.name)
+    if unexpected_artifacts:
+        raise ArtifactValidationError(
+            f"Unexpected material artifacts: {sorted(unexpected_artifacts)}"
+        )
+
+    validators = {
+        ".npz": _validate_npz,
+        ".png": _validate_png,
+        ".msh": _validate_msh,
+    }
+    for name in names:
+        artifact = _validated_notes_path(root / name)
+        if not artifact.is_file():
+            raise ArtifactValidationError(f"Missing required artifact: {name}")
+        if artifact.stat().st_size == 0:
+            raise ArtifactValidationError(f"Required artifact is zero bytes: {name}")
+        try:
+            if artifact.suffix.lower() == ".json":
+                _validate_json(artifact, require_accepted=require_accepted)
+            else:
+                validators[artifact.suffix.lower()](artifact)
+        except ArtifactValidationError:
+            raise
+        except Exception as error:
+            raise ArtifactValidationError(f"Invalid {artifact.suffix} artifact {name}: {error}") from error
+
+
+def _validated_internal_directory(directory: Path, target: Path, prefix: str) -> Path:
+    validated = _validated_notes_path(directory)
+    if validated.parent != target or not validated.name.startswith(prefix):
+        raise RuntimeError(f"Refusing cleanup outside validated {prefix} directory: {validated}")
+    _assert_not_reparse(validated)
+    return validated
+
+
+def _remove_flat_internal_directory(directory: Path, target: Path, prefix: str) -> None:
+    internal = _validated_internal_directory(directory, target, prefix)
+    if not internal.exists():
+        return
+    entries = sorted(internal.iterdir(), key=lambda entry: entry.name)
+    for entry in entries:
+        _assert_not_reparse(entry)
+        if not entry.is_file():
+            raise RuntimeError(f"Refusing to traverse non-file staging entry: {entry}")
+    for entry in entries:
+        entry.unlink()
+    internal.rmdir()
+
+
+def _rollback_publication(
+    *,
+    target: Path,
+    staging: Path,
+    backup: Path | None,
+    promoted: Sequence[str],
+    backed_up: Sequence[str],
+) -> tuple[str, ...]:
+    failures: list[str] = []
+    for name in reversed(tuple(promoted)):
+        try:
+            published = _validated_notes_path(target / name)
+            staged = _validated_notes_path(staging / name)
+            if published.exists():
+                _assert_not_reparse(published)
+                os.replace(published, staged)
+        except BaseException as error:
+            failures.append(
+                f"return promoted {name!r} to staging: "
+                f"{type(error).__name__}: {error}"
+            )
+    if backup is not None:
+        for name in reversed(tuple(backed_up)):
+            try:
+                saved = _validated_notes_path(backup / name)
+                destination = _validated_notes_path(target / name)
+                if not saved.exists():
+                    raise FileNotFoundError(f"backup entry disappeared: {saved}")
+                _assert_not_reparse(saved)
+                os.replace(saved, destination)
+            except BaseException as error:
+                failures.append(
+                    f"restore backup {name!r}: {type(error).__name__}: {error}"
+                )
+    return tuple(failures)
+
+
+def _directory_has_entries(directory: Path) -> bool:
+    internal = _validated_notes_path(directory)
+    _assert_not_reparse(internal)
+    return next(internal.iterdir(), None) is not None
+
+
+@contextmanager
+def staged_publication(
+    target_dir: Path, required_names: Sequence[str]
+) -> Iterator[Path]:
+    """Publish a verified flat inventory and restore prior bytes on failure."""
+    target = _validated_notes_path(target_dir)
+    if not target.is_dir():
+        raise ValueError(f"Publication target does not exist: {target}")
+    names = _validated_required_names(required_names)
+    require_accepted = target.is_relative_to(ASSETS_ROOT.resolve())
+    staging = _validated_notes_path(Path(tempfile.mkdtemp(dir=target, prefix=".staging-")))
+    backup: Path | None = None
+    backed_up: list[str] = []
+    promoted: list[str] = []
+    committed = False
+    try:
+        yield staging
+        validate_artifact_inventory(
+            staging, names, _require_accepted=require_accepted
+        )
+        for name in names:
+            destination = _validated_notes_path(target / name)
+            if destination.exists():
+                _assert_not_reparse(destination)
+                if not destination.is_file():
+                    raise ArtifactValidationError(
+                        f"Existing artifact destination is not a file: {destination}"
+                    )
+        backup = _validated_notes_path(Path(tempfile.mkdtemp(dir=target, prefix=".backup-")))
+        for name in names:
+            existing = target / name
+            if existing.exists():
+                os.replace(existing, backup / name)
+                backed_up.append(name)
+        for name in names:
+            os.replace(staging / name, target / name)
+            promoted.append(name)
+        validate_artifact_inventory(
+            target, names, _require_accepted=require_accepted
+        )
+        committed = True
+    except BaseException as primary_error:
+        recovery_failures: list[str] = []
+        if not committed:
+            try:
+                recovery_failures.extend(
+                    _rollback_publication(
+                        target=target,
+                        staging=staging,
+                        backup=backup,
+                        promoted=promoted,
+                        backed_up=backed_up,
+                    )
+                )
+            except BaseException as error:
+                recovery_failures.append(
+                    "rollback orchestration: "
+                    f"{type(error).__name__}: {error}"
+                )
+        if staging.exists():
+            try:
+                _remove_flat_internal_directory(staging, target, ".staging-")
+            except BaseException as error:
+                recovery_failures.append(
+                    f"clean staging {staging}: {type(error).__name__}: {error}"
+                )
+        if backup is not None and backup.exists():
+            try:
+                backup_has_entries = _directory_has_entries(backup)
+            except BaseException as error:
+                backup_has_entries = True
+                recovery_failures.append(
+                    f"inspect backup {backup}: {type(error).__name__}: {error}"
+                )
+            if backup_has_entries:
+                recovery_failures.append(
+                    f"recovery backup preserved at {backup}"
+                )
+            else:
+                try:
+                    _remove_flat_internal_directory(backup, target, ".backup-")
+                except BaseException as error:
+                    recovery_failures.append(
+                        f"remove empty backup {backup}: {type(error).__name__}: {error}"
+                    )
+        if recovery_failures:
+            primary_error.add_note(
+                "Publication recovery encountered additional failures:\n- "
+                + "\n- ".join(recovery_failures)
+            )
+        raise
+    else:
+        _remove_flat_internal_directory(staging, target, ".staging-")
+        if backup is not None:
+            _remove_flat_internal_directory(backup, target, ".backup-")
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_convergence.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_convergence.py
+from __future__ import annotations
+
+import math
+import unittest
+
+from experiments.common.convergence import (
+    ConvergenceError,
+    GateDecision,
+    evaluate_convergence,
+    require_all_gates,
+)
+
+
+class ConvergenceDecisionTest(unittest.TestCase):
+    def _evaluate(self, **overrides):
+        values = {
+            "mesh_neff": (1.7000 + 1e-8j, 1.7005 + 1e-8j),
+            "domain_neff": (1.7000 + 1e-8j, 1.7005 + 1e-8j),
+            "power_errors": (5e-7, 9e-7),
+            "residuals": (5e-9, 9e-9),
+            "tracked_overlaps": (0.95, 0.81),
+            "closure_errors": (5e-4, 9e-4),
+        }
+        values.update(overrides)
+        return tuple(evaluate_convergence(**values))
+
+    def test_passing_vectors_return_one_named_decision_for_every_shared_gate(self):
+        decisions = self._evaluate()
+
+        self.assertEqual(
+            [decision.name for decision in decisions],
+            [
+                "mesh_neff_drift",
+                "domain_neff_drift",
+                "power_error",
+                "eigenpair_residual",
+                "tracked_overlap",
+                "probability_closure_error",
+            ],
+        )
+        self.assertTrue(all(decision.passed for decision in decisions))
+        self.assertEqual(
+            [(decision.operator, decision.threshold) for decision in decisions],
+            [
+                ("<", 1e-3),
+                ("<", 1e-3),
+                ("<", 1e-6),
+                ("<", 1e-8),
+                (">=", 0.80),
+                ("<", 1e-3),
+            ],
+        )
+        require_all_gates(decisions)
+
+    def test_exact_strict_boundaries_fail_and_overlap_boundary_passes(self):
+        decisions = self._evaluate(
+            mesh_neff=(0.0 + 0j, 1e-3 + 0j),
+            domain_neff=(0.0 + 0j, -1e-3 + 0j),
+            power_errors=(1e-6,),
+            residuals=(1e-8,),
+            tracked_overlaps=(0.80,),
+            closure_errors=(1e-3,),
+        )
+        by_name = {decision.name: decision for decision in decisions}
+
+        self.assertFalse(by_name["mesh_neff_drift"].passed)
+        self.assertFalse(by_name["domain_neff_drift"].passed)
+        self.assertFalse(by_name["power_error"].passed)
+        self.assertFalse(by_name["eigenpair_residual"].passed)
+        self.assertTrue(by_name["tracked_overlap"].passed)
+        self.assertFalse(by_name["probability_closure_error"].passed)
+
+    def test_one_float_below_every_strict_threshold_passes(self):
+        decisions = self._evaluate(
+            mesh_neff=(0.0 + 0j, math.nextafter(1e-3, 0.0) + 0j),
+            domain_neff=(0.0 + 0j, -math.nextafter(1e-3, 0.0) + 0j),
+            power_errors=(math.nextafter(1e-6, 0.0),),
+            residuals=(math.nextafter(1e-8, 0.0),),
+            closure_errors=(math.nextafter(1e-3, 0.0),),
+        )
+
+        self.assertTrue(all(decision.passed for decision in decisions))
+
+    def test_complex_neff_drift_uses_magnitude_not_only_real_part(self):
+        decisions = self._evaluate(
+            mesh_neff=(1.7 + 0j, 1.7 + 0.001j),
+            domain_neff=(1.7 + 0j, 1.7 - 0.001j),
+        )
+
+        self.assertFalse(decisions[0].passed)
+        self.assertFalse(decisions[1].passed)
+        self.assertAlmostEqual(decisions[0].value, 1e-3, places=15)
+        self.assertAlmostEqual(decisions[1].value, 1e-3, places=15)
+
+    def test_require_all_gates_lists_every_failure(self):
+        decisions = self._evaluate(
+            power_errors=(2e-6,),
+            residuals=(2e-8,),
+            tracked_overlaps=(0.79,),
+            closure_errors=(2e-3,),
+        )
+
+        with self.assertRaises(ConvergenceError) as raised:
+            require_all_gates(decisions)
+
+        message = str(raised.exception)
+        for name in (
+            "power_error",
+            "eigenpair_residual",
+            "tracked_overlap",
+            "probability_closure_error",
+        ):
+            self.assertIn(name, message)
+
+    def test_require_all_gates_accepts_driver_specific_decisions_at_exact_boundary(self):
+        extra = (
+            GateDecision("gram_deviation", 1e-3, "<", 1e-3, False),
+            GateDecision("basis_residual", 1e-3, "<", 1e-3, False),
+            GateDecision("full_reduced_discrepancy", 1e-3, "<", 1e-3, False),
+        )
+
+        with self.assertRaises(ConvergenceError) as raised:
+            require_all_gates((*self._evaluate(), *extra))
+
+        for decision in extra:
+            self.assertIn(decision.name, str(raised.exception))
+
+    def test_rejects_empty_nonfinite_or_out_of_range_vectors(self):
+        invalid_cases = (
+            {"mesh_neff": (1.7 + 0j,)},
+            {"domain_neff": ()},
+            {"power_errors": ()},
+            {"residuals": (float("nan"),)},
+            {"tracked_overlaps": (1.01,)},
+            {"closure_errors": (-1e-4,)},
+        )
+
+        for overrides in invalid_cases:
+            with self.subTest(overrides=overrides):
+                with self.assertRaises(ValueError):
+                    self._evaluate(**overrides)
+
+
+if __name__ == "__main__":
+    unittest.main()
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_experiment_plots.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_experiment_plots.py
+from __future__ import annotations
+
+from pathlib import Path
+import tempfile
+import unittest
+
+import numpy as np
+from PIL import Image
+from shapely.geometry import box
+
+from experiments.common.experiment_plots import (
+    plot_convergence,
+    plot_geometry,
+    plot_mode_components,
+    plot_projection,
+    plot_sweep,
+)
+from experiments.common.paths import NOTES_ROOT
+
+
+class ExperimentPlotTest(unittest.TestCase):
+    def _temporary_notes_directory(self):
+        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-plots-")
+
+    def _assert_png(self, output_path: Path, caption: str):
+        with Image.open(output_path) as image:
+            image.load()
+            self.assertGreater(image.width, 0)
+            self.assertGreater(image.height, 0)
+            self.assertEqual(image.format, "PNG")
+            self.assertEqual(image.info.get("Description"), caption)
+
+    def test_all_plotters_write_real_pngs_with_supplied_description(self):
+        caption = "Task 5 signed-field Δφ metadata"
+        axis = np.linspace(-1.0, 1.0, 9)
+        xx, yy = np.meshgrid(axis, axis)
+        mode = {
+            "Ex": np.exp(-(xx**2 + yy**2)) * np.exp(1j * xx),
+            "Ey": yy * np.exp(-(xx**2 + yy**2)),
+            "Hz": xx - 1j * yy,
+        }
+
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            plotters = {
+                "geometry.png": lambda path: plot_geometry(
+                    {"core": box(-0.33, -0.15, 0.33, 0.15)},
+                    box(-1.0, -1.0, 1.0, 1.0),
+                    {"core": "SiN", "cladding": "SiO₂"},
+                    path,
+                    caption,
+                ),
+                "mode.png": lambda path: plot_mode_components(
+                    {"x": axis, "y": axis},
+                    mode,
+                    {"core": box(-0.33, -0.15, 0.33, 0.15)},
+                    path,
+                    caption,
+                ),
+                "projection.png": lambda path: plot_projection(
+                    ("TE₀", "TE₁"),
+                    np.array((0.8 + 0.1j, -0.2j)),
+                    {"guided": 0.69, "radiation_residual": 0.30, "closure_error": 0.01},
+                    path,
+                    caption,
+                ),
+                "sweep.png": lambda path: plot_sweep(
+                    np.array((1.50, 1.55, 1.60)),
+                    {"Re(n_eff)": np.array((1.72, 1.70, 1.68)), "overlap": (0.9, 0.8, 0.7)},
+                    "wavelength (µm)",
+                    "metric",
+                    path,
+                    caption,
+                ),
+                "convergence.png": lambda path: plot_convergence(
+                    ("coarse", "medium", "fine"),
+                    {"power error": (1e-4, 1e-6, 1e-7), "residual": (1e-5, 1e-8, 1e-9)},
+                    {"power error": 1e-6, "residual": 1e-8},
+                    path,
+                    caption,
+                ),
+            }
+            for name, render in plotters.items():
+                with self.subTest(name=name):
+                    output_path = root / name
+                    render(output_path)
+                    self._assert_png(output_path, caption)
+
+    def test_plot_rejects_path_escape_and_nonfinite_data(self):
+        with self.assertRaises(ValueError):
+            plot_sweep(
+                (0.0, 1.0),
+                {"metric": (0.0, 1.0)},
+                "x",
+                "y",
+                NOTES_ROOT.parent / "escaped.png",
+                "escape",
+            )
+
+        with self._temporary_notes_directory() as temporary_directory:
+            with self.assertRaises(ValueError):
+                plot_sweep(
+                    (0.0, 1.0),
+                    {"metric": (0.0, float("nan"))},
+                    "x",
+                    "y",
+                    Path(temporary_directory) / "invalid.png",
+                    "invalid",
+                )
+
+    def test_probability_and_error_plots_reject_nonreal_metrics(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            with self.assertRaises(ValueError):
+                plot_projection(
+                    ("mode",),
+                    (1.0 + 0.0j,),
+                    {"guided_probability": 1.0 + 0.25j},
+                    root / "complex-ledger.png",
+                    "invalid complex ledger",
+                )
+            with self.assertRaises(ValueError):
+                plot_convergence(
+                    ("coarse", "fine"),
+                    {"residual": (1e-6 + 1e-7j, 1e-8 + 0.0j)},
+                    {"residual": 1e-8},
+                    root / "complex-convergence.png",
+                    "invalid complex convergence",
+                )
+
+
+if __name__ == "__main__":
+    unittest.main()
+

diff --git a/dev/null b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_experiment_artifacts.py
new file mode 100644
--- /dev/null
+++ b/notes/07_photon_modes_waveguides_and_loss/experiments/common/test_experiment_artifacts.py
+from __future__ import annotations
+
+import hashlib
+from contextlib import redirect_stderr, redirect_stdout
+import io
+import json
+import os
+from pathlib import Path
+import subprocess
+import tempfile
+import unittest
+from unittest import mock
+
+import meshio
+import numpy as np
+from PIL import Image, PngImagePlugin
+
+from experiments.common import experiment_artifacts
+from experiments.common.convergence import ConvergenceError
+from experiments.common.experiment_artifacts import (
+    ArtifactValidationError,
+    canonical_scientific_parameter_hash,
+    complex_json,
+    staged_publication,
+    validate_artifact_inventory,
+    write_complex_npz,
+    write_results_json,
+)
+from experiments.common.paths import ASSETS_ROOT, NOTES_ROOT
+
+
+RESULT_MEMBERS = {
+    "schema_version",
+    "experiment_id",
+    "status",
+    "generated_at_utc",
+    "command",
+    "input_parameter_file_sha256",
+    "scientific_parameter_sha256",
+    "versions",
+    "inputs",
+    "modes",
+    "source",
+    "projections",
+    "sweeps",
+    "convergence",
+    "acceptance",
+    "limitations",
+    "artifacts",
+}
+
+
+def accepted_record(*, experiment_id="1C", label="café Δφ", status="accepted"):
+    return {
+        "schema_version": 1,
+        "experiment_id": experiment_id,
+        "status": status,
+        "generated_at_utc": "2026-08-16T19:20:30.123456+00:00",
+        "command": ["python", "run_1c.py", "--profile", "production"],
+        "input_parameter_file_sha256": "1" * 64,
+        "scientific_parameter_sha256": "2" * 64,
+        "versions": {"python": "3.12.13", "numpy": "2.5.2", "femwell": "0.1.12"},
+        "inputs": {"label": label, "parameter_status": "planned"},
+        "modes": [{"n_eff": complex_json(1.7 + 2e-9j)}],
+        "source": {"amplitude": complex_json(0.75 - 0.25j)},
+        "projections": [],
+        "sweeps": {},
+        "convergence": [],
+        "acceptance": [],
+        "limitations": ["finite test fixture"],
+        "artifacts": {},
+    }
+
+
+class ArtifactSerializationTest(unittest.TestCase):
+    def _temporary_notes_directory(self):
+        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-artifacts-")
+
+    def test_complex_json_round_trips_finite_scalar(self):
+        encoded = complex_json(-1.25 + 3.5j)
+
+        self.assertEqual(encoded, {"real": -1.25, "imag": 3.5})
+        self.assertEqual(complex(encoded["real"], encoded["imag"]), -1.25 + 3.5j)
+        for value in (complex(float("nan"), 0.0), complex(0.0, float("inf"))):
+            with self.subTest(value=value):
+                with self.assertRaises(ValueError):
+                    complex_json(value)
+
+    def test_canonical_parameter_hash_excludes_only_top_level_status(self):
+        planned = {"experiment_id": "1C", "status": "planned", "nested": {"status": "physical"}}
+        implemented = {**planned, "status": "implemented"}
+        nested_change = {**implemented, "nested": {"status": "changed"}}
+
+        planned_hash = canonical_scientific_parameter_hash(planned)
+        self.assertEqual(planned_hash, canonical_scientific_parameter_hash(implemented))
+        self.assertNotEqual(planned_hash, canonical_scientific_parameter_hash(nested_change))
+        self.assertRegex(planned_hash, r"^[0-9a-f]{64}$")
+
+    def test_results_json_has_exact_schema_sorted_utf8_and_complex_values(self):
+        record = accepted_record()
+        with self._temporary_notes_directory() as temporary_directory:
+            output_path = Path(temporary_directory) / "1c_results.json"
+            write_results_json(record, output_path)
+            raw = output_path.read_bytes()
+            decoded = json.loads(raw.decode("utf-8"))
+
+        self.assertEqual(set(decoded), RESULT_MEMBERS)
+        self.assertEqual(decoded["status"], "accepted")
+        self.assertEqual(decoded["schema_version"], 1)
+        self.assertEqual(decoded["inputs"]["label"], "café Δφ")
+        self.assertEqual(decoded["source"]["amplitude"], {"imag": -0.25, "real": 0.75})
+        self.assertTrue(raw.endswith(b"\n"))
+        self.assertLess(raw.index(b'"acceptance"'), raw.index(b'"artifacts"'))
+
+    def test_results_json_rejects_wrong_schema_status_nonfinite_and_bad_metadata(self):
+        invalid_records = []
+        for key, value in (
+            ("schema_version", 2),
+            ("status", "implemented"),
+            ("generated_at_utc", "2026-08-16T19:20:30"),
+            ("input_parameter_file_sha256", "not-a-sha"),
+            ("versions", {}),
+        ):
+            invalid_records.append({**accepted_record(), key: value})
+        missing = accepted_record()
+        missing.pop("limitations")
+        invalid_records.append(missing)
+        extra = {**accepted_record(), "unexpected": True}
+        invalid_records.append(extra)
+        nonfinite = accepted_record()
+        nonfinite["modes"] = [{"n_eff": {"real": float("nan"), "imag": 0.0}}]
+        invalid_records.append(nonfinite)
+
+        with self._temporary_notes_directory() as temporary_directory:
+            for index, record in enumerate(invalid_records):
+                with self.subTest(index=index):
+                    with self.assertRaises((TypeError, ValueError)):
+                        write_results_json(record, Path(temporary_directory) / f"invalid-{index}.json")
+
+    def test_nonproduction_results_use_test_status_and_remain_valid_artifacts(self):
+        record = accepted_record(status="test")
+        with self._temporary_notes_directory() as temporary_directory:
+            output_path = Path(temporary_directory) / "test_results.json"
+
+            write_results_json(record, output_path)
+            validate_artifact_inventory(Path(temporary_directory), ("test_results.json",))
+
+            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["status"], "test")
+
+    def test_real_asset_publication_rejects_nonproduction_result_status(self):
+        with tempfile.TemporaryDirectory(dir=ASSETS_ROOT, prefix="task5-real-publish-") as directory:
+            target = Path(directory)
+
+            with self.assertRaises(ArtifactValidationError):
+                with staged_publication(target, ("test_results.json",)) as staging:
+                    write_results_json(
+                        accepted_record(status="test"),
+                        staging / "test_results.json",
+                    )
+
+            self.assertFalse((target / "test_results.json").exists())
+
+    def test_direct_real_asset_inventory_rejects_nonproduction_result_status(self):
+        with tempfile.TemporaryDirectory(dir=ASSETS_ROOT, prefix="task5-real-inventory-") as directory:
+            target = Path(directory)
+            write_results_json(
+                accepted_record(status="test"),
+                target / "test_results.json",
+            )
+
+            with self.assertRaises(ArtifactValidationError):
+                validate_artifact_inventory(target, ("test_results.json",))
+
+    def test_complex_npz_round_trips_named_scalar_vector_and_matrix_arrays(self):
+        arrays = {
+            "scalar": np.asarray(1.0 - 2.0j),
+            "vector": np.array((1.0 + 0.5j, -3.0j)),
+            "matrix": np.array(((1.0, 2.0j), (3.0 - 4.0j, 5.0))),
+        }
+        with self._temporary_notes_directory() as temporary_directory:
+            output_path = Path(temporary_directory) / "fields.npz"
+            write_complex_npz(arrays, output_path)
+            with np.load(output_path, allow_pickle=False) as archive:
+                self.assertEqual(
+                    set(archive.files),
+                    {f"{name}_{part}" for name in arrays for part in ("real", "imag")},
+                )
+                for name, expected in arrays.items():
+                    actual = archive[f"{name}_real"] + 1j * archive[f"{name}_imag"]
+                    np.testing.assert_array_equal(actual, expected)
+
+    def test_complex_npz_rejects_nonfinite_values_and_colliding_names(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            for arrays in (
+                {"field": np.array((1.0 + 0j, np.nan + 0j))},
+                {"field_real": np.array((1.0 + 0j,))},
+                {"": np.array((1.0 + 0j,))},
+            ):
+                with self.subTest(names=tuple(arrays)):
+                    with self.assertRaises(ValueError):
+                        write_complex_npz(arrays, root / "invalid.npz")
+
+
+class ArtifactInventoryAndPublicationTest(unittest.TestCase):
+    REQUIRED = ("accepted.json", "fields.npz", "figure.png", "mesh.msh")
+
+    def _temporary_notes_directory(self):
+        return tempfile.TemporaryDirectory(dir=NOTES_ROOT, prefix="task5-publish-")
+
+    def _write_valid_set(self, directory: Path, *, marker: float):
+        record = accepted_record(label=f"set {marker}")
+        record["artifacts"] = {name: name for name in self.REQUIRED}
+        write_results_json(record, directory / "accepted.json")
+        write_complex_npz({"field": np.array((marker + 1j * marker,))}, directory / "fields.npz")
+        image = Image.new("RGB", (3, 2), color=(int(marker) % 255, 20, 30))
+        metadata = PngImagePlugin.PngInfo()
+        metadata.add_text("Description", f"accepted set {marker}")
+        image.save(directory / "figure.png", format="PNG", pnginfo=metadata)
+        meshio.write(
+            directory / "mesh.msh",
+            meshio.Mesh(
+                points=np.array(((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))),
+                cells=(("triangle", np.array(((0, 1, 2),), dtype=int)),),
+                cell_data={
+                    "gmsh:physical": [np.array((1,), dtype=int)],
+                    "gmsh:geometrical": [np.array((1,), dtype=int)],
+                },
+            ),
+            file_format="gmsh22",
+            binary=False,
+        )
+
+    @staticmethod
+    def _sha_set(directory: Path, names):
+        return {
+            name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
+            for name in names
+        }
+
+    def test_inventory_reopens_every_real_format_and_allows_nonartifact_readme(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            self._write_valid_set(root, marker=7.0)
+            (root / "README.md").write_text("reproduction guide", encoding="utf-8")
+
+            validate_artifact_inventory(root, self.REQUIRED)
+
+    def test_inventory_rejects_missing_zero_byte_and_each_invalid_format(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            cases = {
+                "missing": None,
+                "zero-byte": b"",
+                "invalid-json": b"{not-json",
+                "invalid-npz": b"not-a-zip",
+                "invalid-png": b"not-a-png",
+                "invalid-msh": b"not-a-mesh",
+            }
+            for case, replacement in cases.items():
+                case_root = root / case
+                case_root.mkdir()
+                self._write_valid_set(case_root, marker=float(len(case)))
+                if case == "missing":
+                    (case_root / "fields.npz").unlink()
+                elif case == "zero-byte":
+                    (case_root / "figure.png").write_bytes(replacement)
+                else:
+                    suffix = case.removeprefix("invalid-")
+                    name = {
+                        "json": "accepted.json",
+                        "npz": "fields.npz",
+                        "png": "figure.png",
+                        "msh": "mesh.msh",
+                    }[suffix]
+                    (case_root / name).write_bytes(replacement)
+                with self.subTest(case=case):
+                    stdout = io.StringIO()
+                    stderr = io.StringIO()
+                    with redirect_stdout(stdout), redirect_stderr(stderr):
+                        with self.assertRaises(ArtifactValidationError):
+                            validate_artifact_inventory(case_root, self.REQUIRED)
+                    self.assertEqual(stdout.getvalue(), "")
+                    self.assertEqual(stderr.getvalue(), "")
+
+    def test_inventory_rejects_parseable_msh_with_out_of_range_connectivity(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            root = Path(temporary_directory)
+            self._write_valid_set(root, marker=9.0)
+            meshio.write(
+                root / "mesh.msh",
+                meshio.Mesh(
+                    points=np.array(
+                        ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
+                    ),
+                    cells=(("triangle", np.array(((0, 1, 3),), dtype=int)),),
+                    cell_data={
+                        "gmsh:physical": [np.array((1,), dtype=int)],
+                        "gmsh:geometrical": [np.array((1,), dtype=int)],
+                    },
+                ),
+                file_format="gmsh22",
+                binary=False,
+            )
+
+            with self.assertRaises(ArtifactValidationError):
+                validate_artifact_inventory(root, self.REQUIRED)
+
+    def test_inventory_rejects_path_escape_and_reparse_target(self):
+        with self.assertRaises(ValueError):
+            validate_artifact_inventory(NOTES_ROOT.parent, self.REQUIRED)
+
+        with self._temporary_notes_directory() as temporary_directory:
+            parent = Path(temporary_directory)
+            destination = parent / "destination"
+            destination.mkdir()
+            link = parent / "reparse"
+            try:
+                os.symlink(destination, link, target_is_directory=True)
+            except OSError as error:
+                junction = subprocess.run(
+                    ["cmd", "/c", "mklink", "/J", str(link), str(destination)],
+                    capture_output=True,
+                    text=True,
+                    check=False,
+                )
+                if junction.returncode:
+                    self.skipTest(f"creating a directory reparse point is unavailable: {error}")
+            try:
+                with self.assertRaises(ValueError):
+                    validate_artifact_inventory(link, self.REQUIRED)
+            finally:
+                link.rmdir()
+
+    def test_successful_publication_replaces_existing_set_and_removes_internal_directories(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=1.0)
+            before = self._sha_set(target, self.REQUIRED)
+
+            with staged_publication(target, self.REQUIRED) as staging:
+                self._write_valid_set(staging, marker=2.0)
+
+            after = self._sha_set(target, self.REQUIRED)
+            self.assertNotEqual(before, after)
+            validate_artifact_inventory(target, self.REQUIRED)
+            self.assertEqual(
+                [entry.name for entry in target.iterdir() if entry.name.startswith((".staging-", ".backup-"))],
+                [],
+            )
+
+    def test_gate_failure_preserves_existing_set_sha256_byte_for_byte(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=3.0)
+            before = self._sha_set(target, self.REQUIRED)
+
+            with self.assertRaises(ConvergenceError):
+                with staged_publication(target, self.REQUIRED) as staging:
+                    self._write_valid_set(staging, marker=4.0)
+                    raise ConvergenceError("deliberate acceptance-gate failure")
+
+            self.assertEqual(before, self._sha_set(target, self.REQUIRED))
+            validate_artifact_inventory(target, self.REQUIRED)
+
+    def test_mid_promotion_failure_restores_every_existing_byte(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=5.0)
+            before = self._sha_set(target, self.REQUIRED)
+            real_replace = os.replace
+            promotion_count = 0
+
+            def fail_second_promotion(source, destination):
+                nonlocal promotion_count
+                source_path = Path(source)
+                destination_path = Path(destination)
+                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
+                    promotion_count += 1
+                    if promotion_count == 2:
+                        raise OSError("deliberate promotion failure")
+                return real_replace(source, destination)
+
+            with mock.patch("experiments.common.experiment_artifacts.os.replace", side_effect=fail_second_promotion):
+                with self.assertRaisesRegex(OSError, "deliberate promotion failure"):
+                    with staged_publication(target, self.REQUIRED) as staging:
+                        self._write_valid_set(staging, marker=6.0)
+
+            self.assertEqual(before, self._sha_set(target, self.REQUIRED))
+            validate_artifact_inventory(target, self.REQUIRED)
+            self.assertEqual(
+                [entry.name for entry in target.iterdir() if entry.name.startswith((".staging-", ".backup-"))],
+                [],
+            )
+
+    def test_rollback_attempts_every_restore_and_preserves_unrestored_backup(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=10.0)
+            before = self._sha_set(target, self.REQUIRED)
+            real_replace = os.replace
+            promotion_count = 0
+            restore_failed = False
+
+            def fail_promotion_and_one_restore(source, destination):
+                nonlocal promotion_count, restore_failed
+                source_path = Path(source)
+                destination_path = Path(destination)
+                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
+                    promotion_count += 1
+                    if promotion_count == 2:
+                        raise OSError("deliberate primary promotion failure")
+                if (
+                    source_path.parent.name.startswith(".backup-")
+                    and source_path.name == "mesh.msh"
+                    and destination_path.parent == target
+                    and not restore_failed
+                ):
+                    restore_failed = True
+                    raise OSError("deliberate mesh restore failure")
+                return real_replace(source, destination)
+
+            with mock.patch(
+                "experiments.common.experiment_artifacts.os.replace",
+                side_effect=fail_promotion_and_one_restore,
+            ):
+                with self.assertRaisesRegex(
+                    OSError, "deliberate primary promotion failure"
+                ) as raised:
+                    with staged_publication(target, self.REQUIRED) as staging:
+                        self._write_valid_set(staging, marker=11.0)
+
+            for name in self.REQUIRED[:-1]:
+                self.assertEqual(
+                    hashlib.sha256((target / name).read_bytes()).hexdigest(),
+                    before[name],
+                )
+            self.assertFalse((target / "mesh.msh").exists())
+            backups = tuple(
+                entry
+                for entry in target.iterdir()
+                if entry.name.startswith(".backup-")
+            )
+            self.assertEqual(len(backups), 1)
+            self.assertEqual(
+                hashlib.sha256((backups[0] / "mesh.msh").read_bytes()).hexdigest(),
+                before["mesh.msh"],
+            )
+            self.assertFalse(
+                any(entry.name.startswith(".staging-") for entry in target.iterdir())
+            )
+            self.assertIn(
+                "deliberate mesh restore failure",
+                "\n".join(getattr(raised.exception, "__notes__", ())),
+            )
+
+    def test_rollback_contains_reparse_validation_failure_and_continues_recovery(self):
+        with self._temporary_notes_directory() as temporary_directory:
+            target = Path(temporary_directory)
+            self._write_valid_set(target, marker=12.0)
+            before = self._sha_set(target, self.REQUIRED)
+            real_replace = os.replace
+            real_validate = experiment_artifacts._validated_notes_path
+            promotion_count = 0
+            promotion_failed = False
+            validation_failed = False
+
+            def fail_second_promotion(source, destination):
+                nonlocal promotion_count, promotion_failed
+                source_path = Path(source)
+                destination_path = Path(destination)
+                if source_path.parent.name.startswith(".staging-") and destination_path.parent == target:
+                    promotion_count += 1
+                    if promotion_count == 2:
+                        promotion_failed = True
+                        raise OSError("deliberate primary promotion failure")
+                return real_replace(source, destination)
+
+            def reject_one_backup_as_reparse(path):
+                nonlocal validation_failed
+                candidate = Path(path)
+                if (
+                    promotion_failed
+                    and candidate.parent.name.startswith(".backup-")
+                    and candidate.name == "mesh.msh"
+                    and not validation_failed
+                ):
+                    validation_failed = True
+                    raise ValueError("deliberate reparse validation failure")
+                return real_validate(path)
+
+            with mock.patch(
+                "experiments.common.experiment_artifacts.os.replace",
+                side_effect=fail_second_promotion,
+            ), mock.patch(
+                "experiments.common.experiment_artifacts._validated_notes_path",
+                side_effect=reject_one_backup_as_reparse,
+            ):
+                with self.assertRaisesRegex(
+                    OSError, "deliberate primary promotion failure"
+                ) as raised:
+                    with staged_publication(target, self.REQUIRED) as staging:
+                        self._write_valid_set(staging, marker=13.0)
+
+            for name in self.REQUIRED[:-1]:
+                self.assertEqual(
+                    hashlib.sha256((target / name).read_bytes()).hexdigest(),
+                    before[name],
+                )
+            backups = tuple(
+                entry
+                for entry in target.iterdir()
+                if entry.name.startswith(".backup-")
+            )
+            self.assertEqual(len(backups), 1)
+            self.assertEqual(
+                hashlib.sha256((backups[0] / "mesh.msh").read_bytes()).hexdigest(),
+                before["mesh.msh"],
+            )
+            self.assertFalse(
+                any(entry.name.startswith(".staging-") for entry in target.iterdir())
+            )
+            self.assertIn(
+                "deliberate reparse validation failure",
+                "\n".join(getattr(raised.exception, "__notes__", ())),
+            )
+
+
+if __name__ == "__main__":
+    unittest.main()
+

```
