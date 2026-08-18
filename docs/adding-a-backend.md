# Adding a Maxwell backend

The CLI owns validation, environment selection, fingerprinting, acceptance,
records, manifests, and publication. A backend owns only the numerical
translation from a fully materialized `MaxwellCase` to backend-neutral result
data in a caller-owned staging directory.

## Protocol

An extension must expose this logical protocol:

```python
class Backend(Protocol):
    name: str
    analysis_types: tuple[str, ...]

    def validate(self, case: MaxwellCase) -> None: ...
    def solve(self, case: MaxwellCase, staging_dir: Path) -> BackendResult: ...
    def versions(self) -> Mapping[str, str]: ...
    def capabilities(self) -> Mapping[str, object]: ...
```

`name` is a stable fingerprinted identifier. `analysis_types` is a
deterministically ordered tuple of versioned schema values. `validate` must
reject incompatible geometry, materials, boundaries, sources, solver
controls, and outputs before meshing or solving. It must not mutate the case.

`solve` receives a validated, fully defaulted case and an existing empty
staging directory on the target publication filesystem. It returns a
`BackendResult` containing ordinary mappings, NumPy-compatible arrays, and
serializable metadata. Backend-specific mesh, PETSc, SLEPc, DOLFINx, or
FEMWELL objects must not cross this boundary. Files written to staging must be
flat regular files, must not be links, and must never overwrite an existing
entry.

`versions` returns every numerical dependency that can change the result.
Stable package/library identities belong here; transient paths and timestamps
do not. `capabilities` describes environment ownership, supported dimensions,
research versus smoke qualification, field/export support, and any bounded
resource limits.

The current first-party modules predate the formal extension protocol and are
adapted by the CLI: the analytic backend exposes `solve(case)`, FEMWELL
exposes `solve(case, staging_dir, profile=...)`, and the locked DOLFINx cavity
uses its qualified convergence/publication boundary. New backends should
implement the complete protocol instead of copying those compatibility
signatures.

## Registration and environments

Add one `BackendSpec` in
`experiments/maxwell_solver/backend_registry.py`. A supported analysis type
must map to exactly one backend and one isolated environment. Add the same
analysis mapping to `runner.py` only if subprocess execution is required.
Never fall back silently to the ambient Python or a different solver.

If the backend needs a new environment, add reproducible bootstrap inputs, a
fully resolved lock, a real verifier, and an accepted audit. Include the lock
SHA-256 and `versions()` result in the case fingerprint. Do not read user-site
packages or credentials.

## Results, gates, and rendering

Use explicit units and deterministic phase/normalization conventions. Return
all quantities needed for gates and plots; a physical or numerical constant
must not live only in rendering code. Complex JSON values use explicit real
and imaginary members, while portable NPZ/XDMF/HDF5 may retain native arrays.

The CLI evaluates the case's declared gates. A backend must not label its own
result accepted, weaken a threshold, or publish files. Rendering happens only
after the solve and before manifest creation. A failed gate is preserved as
`computed-unaccepted` and cannot enter the accepted cache.

## Tests and evidence

Add tests in this order:

1. registry selection and incompatible-case validation;
2. a failing backend contract test before implementation;
3. numerical invariants and deliberately failing gates;
4. portable array and plot inventory checks;
5. environment isolation and version identity;
6. an end-to-end CLI run proving manifest hashes and failed-gate nonpublication.

Primary numerical proof must use the real solver. Test doubles are appropriate
only below slow/external boundaries and for explicit failure injection. Mark
DOLFINx-dependent tests with the repository marker `maxwell_3d` and run them
with `.environments/maxwell-3d/bin/python`.

Before release, run `git diff --check`, the applicable full pytest selections,
the environment verifier, source-manifest rehashing, and a clean-tree audit.
Document runtime and qualification limits candidly.
