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
TASK_TEMP_ROOT=${TMPDIR:-/tmp}
TEMPORARY_FILES=()

if [[ $TASK_TEMP_ROOT != /* ]]; then
    echo "TMPDIR must be an absolute native-Linux path" >&2
    exit 1
fi

register_temporary_file() {
    local candidate=$1
    if [[ -z $candidate || $candidate != /* || ! -f $candidate || -L $candidate ]]; then
        echo "Refusing to track an invalid temporary file: $candidate" >&2
        return 1
    fi
    case "$candidate" in
        "$TASK_TEMP_ROOT"/maxwell-3d-*|"$PROJECT_ROOT"/environments/.maxwell-3d-lock.*) ;;
        *)
            echo "Refusing to track an out-of-scope temporary file: $candidate" >&2
            return 1
            ;;
    esac
    TEMPORARY_FILES+=("$candidate")
}

cleanup_temporaries() {
    local candidate
    for candidate in "${TEMPORARY_FILES[@]}"; do
        [[ -e $candidate || -L $candidate ]] || continue
        if [[ ! -f $candidate || -L $candidate ]]; then
            echo "Refusing unsafe temporary cleanup target: $candidate" >&2
            continue
        fi
        rm -- "$candidate"
    done
}
trap cleanup_temporaries EXIT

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
import getpass
import os
import platform
import re
import secrets
import stat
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
project = Path.cwd().absolute()

def portable_argument(value):
    if value == command[0]:
        return "external:conda"
    candidate = Path(value)
    if candidate.is_absolute():
        try:
            return candidate.relative_to(project).as_posix()
        except ValueError:
            return "<external-path>"
    return value

def portable_text(value):
    value = value.replace(str(project), "<project>")
    value = value.replace(getpass.getuser(), "<user>")
    return re.sub(r"(?<!:)(?:/home|/tmp|/mnt)/[^\s'\"]+", "<absolute-path>", value)

payload = {
    "scope": scope,
    "command": [portable_argument(value) for value in command],
    "exit_status": status,
    "stdout": portable_text(stdout_path.read_text(encoding="utf-8", errors="replace")),
    "stderr": portable_text(stderr_path.read_text(encoding="utf-8", errors="replace")),
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "platform": platform.platform(),
    "conda_executable": "external:conda",
    "conda_version": (version.stdout or version.stderr).strip(),
}
encoded = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
if hasattr(os, "O_NOFOLLOW"):
    directory_flags |= os.O_NOFOLLOW
parent_fd = os.open(target.parent, directory_flags)
temporary_name = f".{target.name}.tmp-{secrets.token_hex(12)}"
temporary_fd = None
temporary_identity = None
try:
    try:
        destination = os.stat(target.name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        destination = None
    if destination is not None and not stat.S_ISREG(destination.st_mode):
        raise ValueError("native failure evidence destination must be a regular file")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    temporary_fd = os.open(temporary_name, flags, 0o600, dir_fd=parent_fd)
    temporary_identity = os.fstat(temporary_fd)
    view = memoryview(encoded)
    while view:
        written = os.write(temporary_fd, view)
        if written <= 0:
            raise OSError("native failure evidence write made no progress")
        view = view[written:]
    os.fsync(temporary_fd)
    try:
        destination = os.stat(target.name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        destination = None
    if destination is not None and not stat.S_ISREG(destination.st_mode):
        raise ValueError("native failure evidence destination must be a regular file")
    os.replace(
        temporary_name,
        target.name,
        src_dir_fd=parent_fd,
        dst_dir_fd=parent_fd,
    )
    os.fsync(parent_fd)
    temporary_name = ""
    read_flags = os.O_RDONLY | os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        read_flags |= os.O_NOFOLLOW
    verified_fd = os.open(target.name, read_flags, dir_fd=parent_fd)
    try:
        observed = bytearray()
        while True:
            chunk = os.read(verified_fd, 1024 * 1024)
            if not chunk:
                break
            observed.extend(chunk)
    finally:
        os.close(verified_fd)
    if bytes(observed) != encoded:
        raise RuntimeError("native failure evidence changed during publication")
finally:
    if temporary_fd is not None:
        os.close(temporary_fd)
    if temporary_name and temporary_identity is not None:
        try:
            current = os.stat(
                temporary_name, dir_fd=parent_fd, follow_symlinks=False
            )
        except FileNotFoundError:
            current = None
        if current is not None and (
            current.st_dev,
            current.st_ino,
        ) == (
            temporary_identity.st_dev,
            temporary_identity.st_ino,
        ):
            os.unlink(temporary_name, dir_fd=parent_fd)
    os.close(parent_fd)
PY
}

run_solver() {
    local scope=$1
    shift
    local stdout_file stderr_file status
    stdout_file=$(mktemp "$TASK_TEMP_ROOT/maxwell-3d-conda-stdout.XXXXXX")
    register_temporary_file "$stdout_file"
    stderr_file=$(mktemp "$TASK_TEMP_ROOT/maxwell-3d-conda-stderr.XXXXXX")
    register_temporary_file "$stderr_file"
    set +e
    "$@" >"$stdout_file" 2>"$stderr_file"
    status=$?
    set -e
    if [[ $status -ne 0 ]]; then
        write_failure "$scope" "$status" "$stdout_file" "$stderr_file" "$@"
        cat "$stdout_file" >&2
        cat "$stderr_file" >&2
        [[ -n $stdout_file && -f $stdout_file && ! -L $stdout_file ]] && rm -- "$stdout_file"
        [[ -n $stderr_file && -f $stderr_file && ! -L $stderr_file ]] && rm -- "$stderr_file"
        return "$status"
    fi
    [[ -n $stdout_file && -f $stdout_file && ! -L $stdout_file ]] && rm -- "$stdout_file"
    [[ -n $stderr_file && -f $stderr_file && ! -L $stderr_file ]] && rm -- "$stderr_file"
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
else
    if [[ ! -s "$LOCK_FILE" ]]; then
        echo "Missing explicit lock for default bootstrap: $LOCK_FILE" >&2
        exit 1
    fi
    actual_before=$(mktemp "$TASK_TEMP_ROOT/maxwell-3d-explicit-before.XXXXXX")
    register_temporary_file "$actual_before"
    "$CONDA" list --explicit --prefix "$ENVIRONMENT_ROOT" > "$actual_before"
    set +e
    "$JSON_PYTHON" "$PROJECT_ROOT/scripts/verify_maxwell_3d.py" \
        --lock-status --lock-file "$LOCK_FILE" --actual-explicit "$actual_before" \
        --ready-marker "$READY_MARKER"
    lock_status=$?
    set -e
    [[ -n $actual_before && -f $actual_before && ! -L $actual_before ]] && rm -- "$actual_before"
    if [[ $lock_status -eq 4 ]]; then
        SOLVER_COMMAND=("$CONDA" install --yes --prefix "$ENVIRONMENT_ROOT" --file "$LOCK_FILE")
        run_solver "exact-lock-reconcile" "${SOLVER_COMMAND[@]}"
    elif [[ $lock_status -ne 0 && $lock_status -ne 3 ]]; then
        echo "Could not classify the 3D explicit lock state (status $lock_status)" >&2
        exit "$lock_status"
    fi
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
    temporary_lock=$(mktemp "$PROJECT_ROOT/environments/.maxwell-3d-lock.XXXXXX")
    register_temporary_file "$temporary_lock"
    "$CONDA" list --explicit --prefix "$ENVIRONMENT_ROOT" > "$temporary_lock"
    mv "$temporary_lock" "$LOCK_FILE"
fi
"$ENVIRONMENT_PYTHON" "$PROJECT_ROOT/scripts/verify_maxwell_3d.py" --output "$PROJECT_ROOT/environments/linux-3d-audit.json"
# The ready marker is JSON bound to both lock_sha256 and inventory_sha256.
actual_final=$(mktemp "$TASK_TEMP_ROOT/maxwell-3d-explicit-final.XXXXXX")
register_temporary_file "$actual_final"
"$CONDA" list --explicit --prefix "$ENVIRONMENT_ROOT" > "$actual_final"
"$ENVIRONMENT_PYTHON" "$PROJECT_ROOT/scripts/verify_maxwell_3d.py" \
    --lock-status --lock-file "$LOCK_FILE" --actual-explicit "$actual_final" \
    --ready-marker "$READY_MARKER" --write-ready-marker
[[ -n $actual_final && -f $actual_final && ! -L $actual_final ]] && rm -- "$actual_final"
echo "ready=$READY_MARKER"
