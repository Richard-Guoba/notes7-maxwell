# WP-08D native-Meep epsilon audit fix report

## Scope

This report records the narrowly scoped Task 5 fix for native-Meep material
context extraction in the WP-08D reference-equivalence audit.  It started
from clean head `acbca8fc26f0f9aaccbfbfd6fa96d401a511d41e`.

Implementation commit: `f849a478a708fcbb1d6f3a27fe8d394eda28530a`
(`fix: audit native Meep dielectric tensors`).

Changed production behavior is confined to
`experiments.maxwell_device.meep_backend._nondispersive_isotropic_epsilon` and
the three audit call sites that serialize core and cladding epsilon.  The
helper preserves FakeMeep's numeric `.epsilon` behavior.  For native Meep,
where `.epsilon` is callable, it accepts only a finite real isotropic
`epsilon_diag` with zero `epsilon_offdiag` and no susceptibility,
conductivity, or nonlinear electric/magnetic response.  Every malformed,
anisotropic, off-diagonal, non-finite, or dispersive material returns `None`,
so the existing equivalence gate fails closed.

## Native interface confirmation

Using the pinned
`/home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python`:

* Meep version: `1.34.0`.
* `mp.Medium(epsilon=4.0).epsilon` is callable.
* Its nondispersive tensor is `epsilon_diag == (4.0, 4.0, 4.0)` and
  `epsilon_offdiag == (0.0, 0.0, 0.0)`.
* A native `mp.Block(..., material=medium)` retains that `Medium` object.

## RED evidence

Before the production change, the new real-native regression was run with:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_four_port.py \
  -k native_meep_material_audit
```

Result: `1 failed, 13 deselected`.  The failure was exact: the reference
material context contained `{'core_epsilon': None, 'cladding_epsilon': None}`
instead of `{'core_epsilon': 4.0, 'cladding_epsilon': 2.0736}`.

The validation-helper tests also failed before implementation because
`_nondispersive_isotropic_epsilon` did not exist: `3 failed, 17 deselected`
with `AttributeError`.

## GREEN evidence

Native regression and validation, with the same pinned interpreter:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_four_port.py \
  -k 'native_meep or canonicalizer'
```

Result: `9 passed, 13 deselected in 5.80s`.

Focused backend and WP-08D four-port regression:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp06_meep_geometry_adapter.py \
  tests/maxwell_device/test_wp08d_four_port.py
```

Result: `31 passed in 18.93s`.

Focused WP-08D parent identity:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_case.py -k parent
```

Result: `2 passed, 40 deselected in 2.58s`.

Focused WP-08B identity:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08b_identity.py
```

Result: `16 passed in 0.35s`.

`git diff --check` passed before the implementation commit.  No geometry,
campaign schedules, gates, orchestration, result files, or simulation solves
were changed or run.

## Remaining concern

The audit deliberately represents only nondispersive scalar dielectric media.
If a future campaign needs anisotropic, lossy, nonlinear, magnetic, or
frequency-dispersive materials, its reference-equivalence contract needs a
separate tensor/frequency-aware comparison rather than relaxing this helper.

## Recovery round 1/5: magnetic and hostile-material fail-closed audit

Recovery started from clean head
`4d0554d3edf309a0cc174d12fa409ed286ffd3fd`.

Implementation commit: `1ffd5a93d21e1a7e64958e06845743b041045556`
(`fix: reject magnetic Meep media in audit`).

The native-only branch now requires `mu_diag` to be finite and exactly
`(1.0, 1.0, 1.0)` and `mu_offdiag` to be exactly zero before it can serialize
a dielectric epsilon.  Numeric FakeMeep materials continue to use their
existing scalar `.epsilon` branch.  The helper now catches ordinary exceptions
from hostile material attributes, collection `len`, and numeric conversion and
returns `None`, preserving the audit's fail-closed behavior.

### RED evidence

Before this recovery implementation, run with the pinned native interpreter:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_four_port.py \
  -k 'nonunit_magnetic_or_lossy or fails_closed'
```

Result: `5 failed, 2 passed, 22 deselected in 1.18s`.

The real native `mp.Medium(epsilon=4.0, mu=2.0)` and a native medium with
nonzero `mu_offdiag` each incorrectly returned `4.0`.  The hostile attribute,
raising-`len`, and overflowing-`float` cases propagated `RuntimeError` or
`OverflowError` instead of returning `None`.  Native conductivity and
nonlinear media already rejected; the regressions retain that behavior.

### GREEN evidence

Native positive and rejection checks:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_four_port.py \
  -k 'native_meep or canonicalizer or fails_closed'
```

Result: `16 passed, 13 deselected in 5.90s`.

FakeMeep, one-guide/WP-08D four-port compatibility:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp06_meep_geometry_adapter.py \
  tests/maxwell_device/test_wp08d_four_port.py
```

Result: `38 passed in 18.12s`.

WP-08B identity:

```bash
env MPLCONFIGDIR=/tmp/wp08d-native-meep-mpl \
  PYTHONPATH=notes/07_photon_modes_waveguides_and_loss \
  PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -q -p no:cacheprovider \
  tests/maxwell_device/test_wp08b_identity.py
```

Result: `16 passed in 0.33s`.

No geometry, gates, schedules, orchestration, result files, or simulations
were changed or run in this recovery round.
