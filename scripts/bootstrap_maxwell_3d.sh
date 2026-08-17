#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
CONDA=/home/guoba/anaconda3/bin/conda
ENVIRONMENT_ROOT="$PROJECT_ROOT/.environments/maxwell-3d"
ENVIRONMENT_PYTHON="$ENVIRONMENT_ROOT/bin/python"
READY_MARKER="$ENVIRONMENT_ROOT/.notes7-maxwell-ready"
DECLARATION="$PROJECT_ROOT/environments/maxwell-3d.yml"
LOCK_FILE="$PROJECT_ROOT/environments/maxwell-3d-explicit.lock.txt"
FAILURE_FILE="$PROJECT_ROOT/environments/linux-3d-native-normalized-failure.json"
REFRESH_LOCK=0

usage() { echo "Usage: $0 [--refresh-lock]" >&2; }

if [[ ${1:-} == "--refresh-lock" ]]; then
    REFRESH_LOCK=1
    shift
fi
if [[ $# -ne 0 ]]; then usage; exit 2; fi
if [[ ! -x "$CONDA" ]]; then echo "Missing Conda executable: $CONDA" >&2; exit 1; fi

mkdir -p "$PROJECT_ROOT/.environments" "$PROJECT_ROOT/environments"
PACKAGE_SPECS=(
    "python=3.12"
    "fenics-dolfinx=0.11.0"
    "mpich"
    "mpi4py"
    "petsc=*=*complex*"
    # Current binding artifacts use opaque ABI-hash build names; complex core
    # constraints select the compatible complex bindings through dependencies.
    "petsc4py"
    "slepc=*=*complex*"
    "slepc4py"
    "gmsh" "python-gmsh" "meshio" "numpy" "scipy" "pyvista" "pytest" "pip" "setuptools" "wheel"
)

write_native_failure() {
    local exit_status=$1 output_file=$2
    /usr/bin/python3 - "$FAILURE_FILE" "$exit_status" "$output_file" <<'PY'
import json, platform, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
target = Path(sys.argv[1])
status = int(sys.argv[2])
output_path = Path(sys.argv[3])
conda_version = subprocess.check_output(["/home/guoba/anaconda3/bin/conda", "--version"], text=True).strip()
payload = {
    "command": ["/home/guoba/anaconda3/bin/conda", "create", "--yes", "--prefix", ".environments/maxwell-3d", "--override-channels", "-c", "conda-forge", "python=3.12", "fenics-dolfinx=0.11.0", "mpich", "mpi4py", "petsc=*=*complex*", "petsc4py", "slepc=*=*complex*", "slepc4py", "gmsh", "meshio", "numpy", "scipy", "pyvista", "pytest", "pip", "setuptools", "wheel"],
    "exit_status": status,
    "stderr": output_path.read_text(encoding="utf-8", errors="replace"),
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "platform": platform.platform(),
    "conda_version": conda_version,
}
target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
PY
}

if [[ ! -f "$READY_MARKER" ]]; then
    if [[ -e "$ENVIRONMENT_ROOT" ]]; then
        if [[ ! -x "$ENVIRONMENT_PYTHON" ]]; then
            echo "Refusing to replace incomplete environment: $ENVIRONMENT_ROOT" >&2
            exit 1
        fi
    else
        output_file=$(mktemp "${TMPDIR:-/tmp}/maxwell-3d-conda.XXXXXX")
        set +e
        "$CONDA" create --yes --prefix "$ENVIRONMENT_ROOT" --override-channels -c conda-forge "${PACKAGE_SPECS[@]}" >"$output_file" 2>&1
        status=$?
        set -e
        if [[ $status -ne 0 ]]; then
            write_native_failure "$status" "$output_file"
            cat "$output_file" >&2
            echo "Native complex DOLFINx solve failed; evidence: $FAILURE_FILE" >&2
            exit "$status"
        fi
    fi
fi

if [[ $REFRESH_LOCK -eq 1 || ! -f "$READY_MARKER" ]]; then
    "$CONDA" install --yes --prefix "$ENVIRONMENT_ROOT" --override-channels -c conda-forge "${PACKAGE_SPECS[@]}"
fi

"$CONDA" list --prefix "$ENVIRONMENT_ROOT" --json | "$ENVIRONMENT_PYTHON" -c '
import json, sys
packages = json.load(sys.stdin)
if any("openmpi" in (item["name"] + item.get("build_string", "")).lower() for item in packages):
    raise SystemExit("Open MPI package found; refusing this environment")
if not any(item["name"] == "mpich" for item in packages):
    raise SystemExit("MPICH package missing")
'
"$ENVIRONMENT_PYTHON" -m pip install --no-deps --no-build-isolation "$PROJECT_ROOT"
"$ENVIRONMENT_PYTHON" -m pip check
temporary_lock="$LOCK_FILE.tmp"
"$CONDA" list --explicit --prefix "$ENVIRONMENT_ROOT" > "$temporary_lock"
mv "$temporary_lock" "$LOCK_FILE"
"$ENVIRONMENT_PYTHON" "$PROJECT_ROOT/scripts/verify_maxwell_3d.py" --output "$PROJECT_ROOT/environments/linux-3d-audit.json"
printf '%s\n' "$(date -u +%Y%m%dT%H%M%SZ)" > "$READY_MARKER"
echo "ready=$READY_MARKER"
