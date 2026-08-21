"""Fail-closed modal ledgers for path-device output purity."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping
from typing import Any


_CLASSIFICATIONS = {"propagating", "evanescent"}


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _finite_vector(value: object) -> bool:
    return (
        isinstance(value, (list, tuple))
        and len(value) == 3
        and all(_finite_number(component) for component in value)
    )


def _finite_amplitude(value: object) -> bool:
    return (
        isinstance(value, Mapping)
        and set(value) == {"real", "imag"}
        and _finite_number(value["real"])
        and _finite_number(value["imag"])
    )


def _append_once(reasons: list[str], reason: str) -> None:
    if reason not in reasons:
        reasons.append(reason)


def _validate_minimum_purity(value: float) -> float:
    minimum = float(value)
    if not math.isfinite(minimum) or not 0.0 <= minimum <= 1.0:
        raise ValueError("minimum purity must be finite and in [0, 1]")
    return minimum


def evaluate_output_modal_ledger(
    *,
    port_name: str,
    desired_band: int,
    configured_bands: tuple[int, ...],
    signed_monitor_flux: float,
    band_records: tuple[Mapping[str, object], ...],
    minimum_purity: float = 0.0,
) -> dict[str, object]:
    """Calculate purity from forward propagating modes, never signed net flux."""
    minimum = _validate_minimum_purity(minimum_purity)
    configured = tuple(configured_bands)
    raw_records = [dict(record) for record in band_records]
    reasons: list[str] = []

    if (
        not configured
        or any(not isinstance(band, int) or isinstance(band, bool) or band < 1 for band in configured)
        or configured != tuple(range(configured[0], configured[-1] + 1))
    ):
        _append_once(reasons, "configured mode search is not a nonempty contiguous positive range")

    indices = [record.get("band_index") for record in raw_records]
    counts = Counter(index for index in indices if isinstance(index, int) and not isinstance(index, bool))
    for band, count in sorted(counts.items()):
        if count > 1:
            _append_once(reasons, f"mode {band} is duplicated")
    for band in configured:
        if counts.get(band, 0) == 0:
            _append_once(reasons, f"configured mode {band} is missing")
    for index in indices:
        if index not in configured:
            _append_once(reasons, f"unconfigured mode {index!r} is present")

    propagating: list[dict[str, object]] = []
    evanescent_bands: list[int] = []
    classifications: dict[int, str] = {}
    for record in raw_records:
        band = record.get("band_index")
        if not isinstance(band, int) or isinstance(band, bool):
            _append_once(reasons, "mode record has an invalid band index")
            continue
        classification = record.get("classification")
        if classification not in _CLASSIFICATIONS:
            _append_once(reasons, f"mode {band} has unsupported classification")
            continue
        if band not in classifications:
            classifications[band] = str(classification)
        if classification == "evanescent":
            evanescent_bands.append(band)
            continue

        for name in ("forward_power", "backward_power"):
            value = record.get(name)
            if not _finite_number(value):
                _append_once(reasons, f"mode {band} {name.replace('_', ' ')} is not finite")
            elif float(value) < 0.0:
                _append_once(reasons, f"mode {band} {name.replace('_', ' ')} is negative")
        for name in ("forward_amplitude", "backward_amplitude"):
            if not _finite_amplitude(record.get(name)):
                _append_once(reasons, f"mode {band} {name.replace('_', ' ')} is invalid")
        velocity = record.get("group_velocity")
        if not _finite_number(velocity) or float(velocity) == 0.0:
            _append_once(reasons, f"mode {band} group velocity is not finite and nonzero")
        if not _finite_vector(record.get("kpoint")):
            _append_once(reasons, f"mode {band} wavevector is invalid")
        if not _finite_vector(record.get("dominant_kpoint")):
            _append_once(reasons, f"mode {band} dominant wavevector is invalid")
        outgoing = record.get("outgoing_direction_index")
        incoming = record.get("incoming_direction_index")
        if {outgoing, incoming} != {0, 1}:
            _append_once(reasons, f"mode {band} direction indices are ambiguous")
        propagating.append(record)

    desired_record = next(
        (record for record in propagating if record.get("band_index") == desired_band),
        None,
    )
    if desired_record is None:
        _append_once(reasons, f"desired mode {desired_band} is not propagating")

    forward_values = [record.get("forward_power") for record in propagating]
    backward_values = [record.get("backward_power") for record in propagating]
    forward_total = (
        sum(float(value) for value in forward_values)
        if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in forward_values)
        else float("nan")
    )
    backward_total = (
        sum(float(value) for value in backward_values)
        if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in backward_values)
        else float("nan")
    )
    desired_forward = (
        float(desired_record["forward_power"])
        if desired_record is not None
        and isinstance(desired_record.get("forward_power"), (int, float))
        and not isinstance(desired_record.get("forward_power"), bool)
        else None
    )

    if not math.isfinite(forward_total) or forward_total <= 0.0:
        _append_once(reasons, "forward modal denominator is not positive")
    if not math.isfinite(backward_total) or backward_total < 0.0:
        _append_once(reasons, "backward modal total is invalid")
    modal_net_flux = forward_total - backward_total
    if not math.isfinite(modal_net_flux):
        _append_once(reasons, "modal net flux is not finite")
    elif modal_net_flux < 0.0:
        _append_once(reasons, "modal net flux is negative")

    signed_flux = float(signed_monitor_flux)
    if not math.isfinite(signed_flux):
        _append_once(reasons, "signed monitor flux is not finite")
    elif signed_flux <= 0.0:
        _append_once(reasons, "signed monitor flux is not positive")
    if math.isfinite(modal_net_flux) and math.isfinite(signed_flux) and modal_net_flux > signed_flux:
        _append_once(reasons, "modal net flux exceeds signed monitor flux")

    purity = (
        desired_forward / forward_total
        if desired_forward is not None and math.isfinite(forward_total) and forward_total != 0.0
        else None
    )
    if purity is None or not math.isfinite(purity) or not 0.0 <= purity <= 1.0:
        _append_once(reasons, "purity is not finite and in [0, 1]")
    coverage = (
        modal_net_flux / signed_flux
        if math.isfinite(modal_net_flux) and math.isfinite(signed_flux) and signed_flux != 0.0
        else None
    )
    if coverage is None or not math.isfinite(coverage) or not 0.0 <= coverage <= 1.0:
        _append_once(reasons, "modal coverage is not finite and in [0, 1]")
    legacy = (
        desired_forward / signed_flux
        if desired_forward is not None and math.isfinite(signed_flux) and signed_flux != 0.0
        else None
    )

    structural_prefixes = (
        "configured mode ", "mode record ", "unconfigured mode ", "mode ",
    )
    search_reasons = [
        reason
        for reason in reasons
        if reason.startswith(structural_prefixes)
        or reason.startswith("configured mode search")
        or reason.startswith("desired mode")
    ]
    search_complete = not search_reasons
    coverage_consistent = not any(
        reason.startswith(("signed monitor", "modal net", "modal coverage", "backward modal"))
        for reason in reasons
    )
    purity_mathematically_valid = (
        purity is not None and math.isfinite(purity) and 0.0 <= purity <= 1.0
        and math.isfinite(forward_total) and forward_total > 0.0
        and desired_forward is not None and math.isfinite(desired_forward) and desired_forward >= 0.0
    )
    purity_usable = search_complete and coverage_consistent and purity_mathematically_valid

    return {
        "port_name": port_name,
        "configured_bands": list(configured),
        "desired_band": desired_band,
        "band_records": raw_records,
        "propagating_bands": sorted(
            record["band_index"] for record in propagating if isinstance(record.get("band_index"), int)
        ),
        "evanescent_bands": sorted(evanescent_bands),
        "band_classifications": {str(key): value for key, value in sorted(classifications.items())},
        "desired_forward_modal_power": desired_forward,
        "forward_modal_total": forward_total,
        "backward_modal_total": backward_total,
        "modal_net_flux": modal_net_flux,
        "signed_monitor_flux": signed_flux,
        "modal_coverage_fraction": coverage,
        "unrepresented_signed_monitor_flux": signed_flux - modal_net_flux,
        "purity": purity,
        "minimum_purity": minimum,
        "legacy_forward_mode_over_signed_flux_ratio": legacy,
        "search_complete": search_complete,
        "coverage_consistent": coverage_consistent,
        "purity_usable": purity_usable,
        "purity_accepted": bool(purity_usable and purity is not None and purity >= minimum),
        "invalidity_reasons": reasons,
    }


def aggregate_modal_ledgers(
    ledgers: Mapping[str, Mapping[str, object]],
    *,
    minimum_purity: float = 0.0,
) -> dict[str, object]:
    """Aggregate raw forward-modal operands across output ports."""
    minimum = _validate_minimum_purity(minimum_purity)
    reasons: list[str] = []
    records = {name: dict(ledger) for name, ledger in ledgers.items()}
    if not records:
        reasons.append("output modal ledgers are missing")

    search_semantics = {
        (
            tuple(ledger.get("configured_bands", [])),
            tuple(sorted(dict(ledger.get("band_classifications", {})).items())),
        )
        for ledger in records.values()
    }
    if len(search_semantics) > 1:
        reasons.append("output mode searches are inconsistent")
    if not all(ledger.get("search_complete") is True for ledger in records.values()):
        reasons.append("one or more output mode searches are incomplete")
    if not all(ledger.get("coverage_consistent") is True for ledger in records.values()):
        reasons.append("one or more output modal coverages are inconsistent")

    def total(key: str) -> float:
        values = [ledger.get(key) for ledger in records.values()]
        if not all(_finite_number(value) for value in values):
            return float("nan")
        return sum(float(value) for value in values)

    desired = total("desired_forward_modal_power")
    forward = total("forward_modal_total")
    backward = total("backward_modal_total")
    signed_flux = total("signed_monitor_flux")
    modal_net_flux = forward - backward
    purity = desired / forward if math.isfinite(forward) and forward != 0.0 else None
    coverage = (
        modal_net_flux / signed_flux
        if math.isfinite(modal_net_flux) and math.isfinite(signed_flux) and signed_flux != 0.0
        else None
    )
    legacy = desired / signed_flux if math.isfinite(desired) and math.isfinite(signed_flux) and signed_flux != 0.0 else None

    if not math.isfinite(forward) or forward <= 0.0:
        reasons.append("aggregate forward modal denominator is not positive")
    if purity is None or not math.isfinite(purity) or not 0.0 <= purity <= 1.0:
        reasons.append("aggregate purity is not finite and in [0, 1]")
    if coverage is None or not math.isfinite(coverage) or not 0.0 <= coverage <= 1.0:
        reasons.append("aggregate modal coverage is not finite and in [0, 1]")

    search_complete = not any("search" in reason for reason in reasons)
    coverage_consistent = not any("coverage" in reason for reason in reasons)
    purity_usable = (
        bool(records)
        and search_complete
        and coverage_consistent
        and all(ledger.get("purity_usable") is True for ledger in records.values())
        and purity is not None
        and math.isfinite(purity)
        and 0.0 <= purity <= 1.0
    )
    return {
        "output_port_names": sorted(records),
        "output_ledgers": records,
        "desired_forward_modal_power": desired,
        "forward_modal_total": forward,
        "backward_modal_total": backward,
        "modal_net_flux": modal_net_flux,
        "signed_monitor_flux": signed_flux,
        "modal_coverage_fraction": coverage,
        "unrepresented_signed_monitor_flux": signed_flux - modal_net_flux,
        "purity": purity,
        "minimum_purity": minimum,
        "legacy_forward_mode_over_signed_flux_ratio": legacy,
        "search_complete": search_complete,
        "coverage_consistent": coverage_consistent,
        "purity_usable": purity_usable,
        "purity_accepted": bool(purity_usable and purity is not None and purity >= minimum),
        "invalidity_reasons": reasons,
    }
