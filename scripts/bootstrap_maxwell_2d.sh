#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
ENVIRONMENT_ROOT="$PROJECT_ROOT/.environments/maxwell-2d"
ENVIRONMENT_PYTHON="$ENVIRONMENT_ROOT/bin/python"
READY_MARKER="$ENVIRONMENT_ROOT/.notes7-maxwell-ready"
INPUT_FILE="$PROJECT_ROOT/environments/requirements-linux-2d.in"
LOCK_FILE="$PROJECT_ROOT/environments/requirements-linux-2d.lock"
SYSTEM_PACKAGES_FILE="$PROJECT_ROOT/environments/system-packages-linux-2d.txt"
RUNTIME_HOOK_SOURCE="$PROJECT_ROOT/environments/notes7_maxwell_runtime.py"
RUNTIME_HOOK_DECLARATION="$PROJECT_ROOT/environments/notes7_maxwell_runtime.pth"
LOG_DIRECTORY="$PROJECT_ROOT/environments/logs"
REFRESH_LOCK=0

usage() {
    echo "Usage: $0 [--refresh-lock]" >&2
}

if [[ ${1:-} == "--refresh-lock" ]]; then
    REFRESH_LOCK=1
    shift
fi
if [[ $# -ne 0 ]]; then
    usage
    exit 2
fi

mkdir -p "$PROJECT_ROOT/.environments" "$LOG_DIRECTORY"
TIMESTAMP=$(date -u +%Y%m%dT%H%M%SZ)
LOG_FILE="$LOG_DIRECTORY/bootstrap-maxwell-2d-$TIMESTAMP.log"
exec > >(tee -a "$LOG_FILE") 2>&1

echo "project_root=$PROJECT_ROOT"
echo "environment_root=$ENVIRONMENT_ROOT"
echo "python_seed=$(/usr/bin/python3.12 --version 2>&1)"

if [[ -e "$ENVIRONMENT_ROOT" && ! -f "$READY_MARKER" ]]; then
    echo "Refusing to replace incomplete environment: $ENVIRONMENT_ROOT" >&2
    exit 1
fi

if [[ ! -e "$ENVIRONMENT_ROOT" ]]; then
    /usr/bin/python3.12 -m venv "$ENVIRONMENT_ROOT"
fi

"$ENVIRONMENT_PYTHON" -m pip install "pip==25.3"
"$ENVIRONMENT_PYTHON" -m pip install "build==1.3.0" "pip-tools==7.5.2"

if [[ ! -s "$LOCK_FILE" || $REFRESH_LOCK -eq 1 ]]; then
    (
        cd "$PROJECT_ROOT"
        "$ENVIRONMENT_PYTHON" -m piptools compile \
            --resolver=backtracking \
            --strip-extras \
            --allow-unsafe \
            --no-emit-index-url \
            --no-emit-trusted-host \
            --output-file environments/requirements-linux-2d.lock \
            environments/requirements-linux-2d.in
    )
fi

"$ENVIRONMENT_PYTHON" -m pip install --requirement "$LOCK_FILE"
"$ENVIRONMENT_PYTHON" -m pip install --editable "$PROJECT_ROOT"

RUNTIME_ROOT="$ENVIRONMENT_ROOT/.runtime"
RUNTIME_LIBRARY_DIRECTORY="$RUNTIME_ROOT/usr/lib/x86_64-linux-gnu"
if [[ ! -f "$RUNTIME_LIBRARY_DIRECTORY/libGLU.so.1" ]]; then
    SYSTEM_PACKAGE_DIRECTORY="$ENVIRONMENT_ROOT/.system-packages"
    mkdir -p "$SYSTEM_PACKAGE_DIRECTORY"
    (
        cd "$SYSTEM_PACKAGE_DIRECTORY"
        while IFS= read -r system_package; do
            [[ -z "$system_package" || "$system_package" == \#* ]] && continue
            apt-get download "$system_package"
        done < "$SYSTEM_PACKAGES_FILE"
    )
    mapfile -d '' SYSTEM_PACKAGE_ARCHIVES < <(
        find "$SYSTEM_PACKAGE_DIRECTORY" -maxdepth 1 -type f -name '*.deb' -print0
    )
    if [[ ${#SYSTEM_PACKAGE_ARCHIVES[@]} -ne 2 ]]; then
        echo "Expected exactly two rootless runtime packages" >&2
        exit 1
    fi
    for system_package_archive in "${SYSTEM_PACKAGE_ARCHIVES[@]}"; do
        dpkg-deb --extract "$system_package_archive" "$RUNTIME_ROOT"
    done
fi

SITE_PACKAGES=$("$ENVIRONMENT_PYTHON" -c \
    'import sysconfig; print(sysconfig.get_paths()["purelib"])')
case "$SITE_PACKAGES" in
    "$ENVIRONMENT_ROOT"/*) ;;
    *) echo "Unexpected site-packages path: $SITE_PACKAGES" >&2; exit 1 ;;
esac
install -m 0644 "$RUNTIME_HOOK_SOURCE" "$SITE_PACKAGES/notes7_maxwell_runtime.py"
install -m 0644 \
    "$RUNTIME_HOOK_DECLARATION" "$SITE_PACKAGES/notes7_maxwell_runtime.pth"
"$ENVIRONMENT_PYTHON" -m pip check

printf '%s\n' "$TIMESTAMP" > "$READY_MARKER"
echo "ready=$READY_MARKER"
echo "log=$LOG_FILE"
