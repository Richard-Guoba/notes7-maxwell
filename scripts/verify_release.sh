#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
cd "$PROJECT_ROOT"

usage() {
    echo "Usage: $0 [--2d|--3d|--all]" >&2
}

selection=${1:---all}
if [[ $# -gt 1 || $selection != "--2d" && $selection != "--3d" && $selection != "--all" ]]; then
    usage
    exit 2
fi

run_2d() {
    local python=.environments/maxwell-2d/bin/python
    "$python" -m pytest -q \
        tests/maxwell_solver/test_analytic_backend.py \
        tests/maxwell_solver/test_backend_registry.py \
        tests/maxwell_solver/test_cli.py \
        tests/maxwell_solver/test_end_to_end.py \
        tests/maxwell_solver/test_environment_2d.py \
        tests/maxwell_solver/test_femwell_adapter.py \
        tests/maxwell_solver/test_launcher.py \
        tests/maxwell_solver/test_migrate_maxwell_2d_lock_identity.py \
        tests/maxwell_solver/test_packaging.py \
        tests/maxwell_solver/test_publication.py \
        tests/maxwell_solver/test_qualification_2d.py \
        tests/maxwell_solver/test_records.py \
        tests/maxwell_solver/test_regression_2d.py \
        tests/maxwell_solver/test_release_hardening.py \
        tests/maxwell_solver/test_runner.py \
        tests/maxwell_solver/test_schema.py \
        tests/maxwell_solver/test_validation.py \
        tests/maxwell_solver/test_visualization_2d.py

    # Exercise the snapshot tool itself. Historical duplicate-basename tests below
    # notes/.../docs/.../snapshots are immutable evidence, not live test targets.
    "$python" -m pytest -q tests/test_import_notes7_snapshot.py
}

run_3d() {
    local python=.environments/maxwell-3d/bin/python
    "$python" -m pytest -q tests/maxwell_solver/test_environment_3d.py
    "$python" -m pytest -q -m maxwell_3d \
        tests/maxwell_solver/test_cavity_acceptance.py \
        tests/maxwell_solver/test_cavity_mesh.py \
        tests/maxwell_solver/test_cavity_reference.py \
        tests/maxwell_solver/test_dolfinx_3d.py \
        tests/maxwell_solver/test_visualization_3d.py
}

case "$selection" in
    --2d) run_2d ;;
    --3d) run_3d ;;
    --all) run_2d; run_3d ;;
esac
