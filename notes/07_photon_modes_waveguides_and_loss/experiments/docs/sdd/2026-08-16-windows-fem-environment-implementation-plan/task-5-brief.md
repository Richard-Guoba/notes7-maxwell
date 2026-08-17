### Task 5: Implement dependency and FEM smoke verification

**Files:**
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/verify_environment.py`
- Create: `notes/07_photon_modes_waveguides_and_loss/experiments/environment/test_verify_environment.py`

**Interfaces:**
- Consumes: installed direct dependencies and `require_within_notes(path)`.
- Produces: `verify_imports()`, `run_mesh_and_mode_smoke(work_dir)`, `write_report(report, path)`, and process exit status 0 only after a successful smoke run.

- [ ] **Step 1: Write bootstrap-safe failing tests**

Keep third-party imports inside verification functions. Test with `unittest.mock` that `verify_imports()` requests every declared import and that `write_report()` writes valid JSON beneath a temporary directory inside `environment/logs/`. Also assert that an import failure raises `RuntimeError` naming the failed module.

- [ ] **Step 2: Run the verifier tests and confirm failure**

Run:

```powershell
& 'C:\Users\29440\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest 'notes\07_photon_modes_waveguides_and_loss\experiments\environment\test_verify_environment.py' -v
```

Expected: FAIL because `verify_environment.py` does not exist.

- [ ] **Step 3: Implement import reporting**

Define this exact import/distribution mapping:

```python
DIRECT_IMPORTS = {
    "numpy": "numpy",
    "scipy": "scipy",
    "matplotlib": "matplotlib",
    "PIL": "Pillow",
    "shapely": "shapely",
    "gmsh": "gmsh",
    "meshio": "meshio",
    "skfem": "scikit-fem",
    "femwell": "femwell",
    "pytest": "pytest",
}
```

`verify_imports()` imports each key with `importlib.import_module`, reads its installed distribution version with `importlib.metadata.version`, and returns a mapping from import name to version. Convert any exception into `RuntimeError(f"Dependency import failed: {name}")` while preserving the cause.

- [ ] **Step 4: Implement the mesh and mode smoke problem**

Inside `run_mesh_and_mode_smoke(work_dir)`, import the FEM packages locally. Construct a `1.0 um` by `0.5 um` rectangular core of index `2.0` inside a `4.0 um` square cladding of index `1.44`, at wavelength `1.55 um`. Use `mesh_from_OrderedDict` with core resolution `0.08 um` and default maximum resolution `0.40 um`; read the mesh through `meshio`/`skfem`; construct `Basis(mesh, ElementTriP0(), intorder=4)`; assign piecewise epsilon; and call:

```python
modes = compute_modes(
    basis0,
    epsilon,
    wavelength=1.55,
    num_modes=1,
    n_guess=1.8,
)
```

Require at least one triangular cell and require `1.44 < real(modes[0].n_eff) < 2.0`. Return a JSON-compatible record with status `smoke-test`, mesh path, triangle count, effective index, and the fixed smoke inputs. The record must state `research_experiment: false`.

- [ ] **Step 5: Implement reporting and the command-line entry point**

Resolve the Notes 7 root relative to the verifier file. Before importing the
common package, add that resolved Notes 7 root to `sys.path` exactly once:

```python
NOTES_ROOT = Path(__file__).resolve().parents[2]
if str(NOTES_ROOT) not in sys.path:
    sys.path.insert(0, str(NOTES_ROOT))

from experiments.common.paths import require_within_notes
```

Create a unique timestamped work directory and report beneath
`environment/logs/`, check both with `require_within_notes`, run import and
smoke verification, and write UTF-8 indented JSON. Print only the report path
and a one-line summary. Return 0 after success and 1 after printing a concise
error to stderr.

- [ ] **Step 6: Run the bootstrap-safe verifier unit tests**

Run the Step 2 command.

Expected: tests for import mapping, error conversion, and JSON reporting pass without requiring the third-party stack to be installed.

---

