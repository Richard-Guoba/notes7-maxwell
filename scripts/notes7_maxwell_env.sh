#!/bin/sh

notes7_maxwell_project_root() {
    notes7_env_script_dir=$(CDPATH= cd -- "$(dirname -- "$1")" && pwd)
    CDPATH= cd -- "$notes7_env_script_dir/.." && pwd
}

notes7_maxwell_python() {
    notes7_env_project_root=$1
    notes7_env_name=$2
    printf '%s\n' "$notes7_env_project_root/.environments/$notes7_env_name/bin/python"
}

