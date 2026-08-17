#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
ENVIRONMENT_ROOT="$PROJECT_ROOT/.environments/maxwell-3d"
ENVIRONMENT_PYTHON="$ENVIRONMENT_ROOT/bin/python"
READY_MARKER="$ENVIRONMENT_ROOT/.notes7-maxwell-ready"
LOCK_FILE="$PROJECT_ROOT/environments/maxwell-3d-explicit.lock.txt"
LATEST_FAILURE_FILE="$PROJECT_ROOT/environments/linux-3d-native-failure-latest.json"
REFRESH_LOCK=0

usage() { echo "Usage: $0 [--refresh-lock]" >&2; }

if [[ ${1:-} == "--refresh-lock" ]]; then
    REFRESH_LOCK=1
    shift
fi
if [[ $# -ne 0 ]]; then usage; exit 2; fi

if [[ -n ${CONDA_EXE:-} && -x ${CONDA_EXE:-} ]]; then
    CONDA=$CONDA_EXE
elif CONDA=$(command -v conda 2>/dev/null); then
    :
else
    echo "Conda executable not found; set CONDA_EXE or add conda to PATH" >&2
    exit 1
fi

if [[ -x "$ENVIRONMENT_PYTHON" ]]; then
    JSON_PYTHON=$ENVIRONMENT_PYTHON
elif JSON_PYTHON=$(command -v python3 2>/dev/null); then
    :
elif JSON_PYTHON=$(command -v python 2>/dev/null); then
    :
else
    echo "No Python interpreter is available to write native failure evidence" >&2
    exit 1
fi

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

write_failure() {
    local scope=$1 status=$2 stdout_file=$3 stderr_file=$4
    shift 4
    "$JSON_PYTHON" - "$LATEST_FAILURE_FILE" "$scope" "$status" "$stdout_file" "$stderr_file" "$@" <<'PY'
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

target = Path(sys.argv[1])
scope = sys.argv[2]
status = int(sys.argv[3])
stdout_path = Path(sys.argv[4])
stderr_path = Path(sys.argv[5])
command = sys.argv[6:]
version = subprocess.run([command[0], "--version"], text=True, capture_output=True, check=False)
payload = {
    "scope": scope,
    "command": command,
    "exit_status": status,
    "stdout": stdout_path.read_text(encoding="utf-8", errors="replace"),
    "stderr": stderr_path.read_text(encoding="utf-8", errors="replace"),
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "platform": platform.platform(),
    "conda_executable": command[0],
    "conda_version": (version.stdout or version.stderr).strip(),
}
temporary = target.with_suffix(target.suffix + ".tmp")
temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
temporary.replace(target)
PY
}

run_solver() {
    local scope=$1
    shift
    local stdout_file stderr_file status
    stdout_file=$(mktemp "${TMPDIR:-/tmp}/maxwell-3d-conda-stdout.XXXXXX")
    stderr_file=$(mktemp "${TMPDIR:-/tmp}/maxwell-3d-conda-stderr.XXXXXX")
    set +e
    "$@" >"$stdout_file" 2>"$stderr_file"
    status=$?
    set -e
    if [[ $status -ne 0 ]]; then
        write_failure "$scope" "$status" "$stdout_file" "$stderr_file" "$@"
        cat "$stdout_file" >&2
        cat "$stderr_file" >&2
        return "$status"
    fi
}

if [[ ! -e "$ENVIRONMENT_ROOT" ]]; then
    if [[ $REFRESH_LOCK -eq 1 ]]; then
        SOLVER_COMMAND=("$CONDA" create --yes --prefix "$ENVIRONMENT_ROOT" --override-channels -c conda-forge "${PACKAGE_SPECS[@]}")
        run_solver "refresh-create" "${SOLVER_COMMAND[@]}"
    else
        if [[ ! -s "$LOCK_FILE" ]]; then
            echo "Missing explicit lock for default bootstrap: $LOCK_FILE" >&2
            exit 1
        fi
        SOLVER_COMMAND=("$CONDA" create --yes --prefix "$ENVIRONMENT_ROOT" --file "$LOCK_FILE")
        run_solver "exact-lock-create" "${SOLVER_COMMAND[@]}"
    fi
elif [[ ! -x "$ENVIRONMENT_PYTHON" ]]; then
    echo "Refusing to replace incomplete environment: $ENVIRONMENT_ROOT" >&2
    exit 1
elif [[ $REFRESH_LOCK -eq 1 ]]; then
    SOLVER_COMMAND=("$CONDA" install --yes --prefix "$ENVIRONMENT_ROOT" --override-channels -c conda-forge "${PACKAGE_SPECS[@]}")
    run_solver "refresh-install" "${SOLVER_COMMAND[@]}"
elif [[ ! -f "$READY_MARKER" ]]; then
    if [[ ! -s "$LOCK_FILE" ]]; then
        echo "Missing explicit lock for default bootstrap: $LOCK_FILE" >&2
        exit 1
    fi
    SOLVER_COMMAND=("$CONDA" install --yes --prefix "$ENVIRONMENT_ROOT" --file "$LOCK_FILE")
    run_solver "exact-lock-resume" "${SOLVER_COMMAND[@]}"
fi

"$CONDA" list --prefix "$ENVIRONMENT_ROOT" --json | "$ENVIRONMENT_PYTHON" -c '
import json, sys
packages = json.load(sys.stdin)
if any("openmpi" in (item["name"] + item.get("build_string", "")).lower() for item in packages):
    raise SystemExit("Open MPI package found; refusing this environment")
if not any(item["name"] == "mpich" for item in packages):
    raise SystemExit("MPICH package missing")
'
"$ENVIRONMENT_PYTHON" -m pip install --no-deps --no-build-isolation --editable "$PROJECT_ROOT"
"$ENVIRONMENT_PYTHON" -m pip check
if [[ $REFRESH_LOCK -eq 1 ]]; then
    temporary_lock="$LOCK_FILE.tmp"
    "$CONDA" list --explicit --prefix "$ENVIRONMENT_ROOT" > "$temporary_lock"
    mv "$temporary_lock" "$LOCK_FILE"
fi
"$ENVIRONMENT_PYTHON" "$PROJECT_ROOT/scripts/verify_maxwell_3d.py" --output "$PROJECT_ROOT/environments/linux-3d-audit.json"
printf '%s\n' "$(date -u +%Y%m%dT%H%M%SZ)" > "$READY_MARKER"
echo "ready=$READY_MARKER"
