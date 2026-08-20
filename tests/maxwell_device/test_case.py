from __future__ import annotations

import importlib

import pytest


def _case_module():
    try:
        return importlib.import_module("experiments.maxwell_device.case")
    except ModuleNotFoundError:
        pytest.fail("experiments.maxwell_device.case is not implemented")


def test_valid_qualification_case_is_canonical(valid_case_record):
    case = _case_module().DeviceCase.model_validate(valid_case_record)

    assert case.case_id == "circular_bend_pilot"
    assert case.research_experiment is False
    assert case.solver.convergence_resolutions == [10, 14, 18]
    assert case.canonical_record()["geometry"]["kind"] == "circular_bend"


def test_bend_radius_must_exceed_half_width(valid_case_record):
    valid_case_record["geometry"]["radius_um"] = 0.4

    with pytest.raises(ValueError, match="radius"):
        _case_module().DeviceCase.model_validate(valid_case_record)


def test_convergence_resolutions_must_increase(valid_case_record):
    valid_case_record["solver"]["convergence_resolutions"] = [10, 18, 14]

    with pytest.raises(ValueError, match="increasing"):
        _case_module().DeviceCase.model_validate(valid_case_record)


def test_qualification_profile_cannot_claim_research(valid_case_record):
    valid_case_record["research_experiment"] = True

    with pytest.raises(ValueError, match="qualification"):
        _case_module().DeviceCase.model_validate(valid_case_record)
