# Experiment 1B — symmetric slab validation

See the [five-stage experiment record](../../../notes_experiment.md).

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless symmetric slab has half-width `0.25 um`, core index
`2.0`, cladding index `1.44`, and vacuum wavelength `1.55 um`. The TE and TM
scalar branches solve `d^2F/dx^2 + (k_0^2 n(x)^2 - beta^2)F = 0` with
`F=E_y` for TE and `F=H_y` for TM and longitudinal factor
`exp(+i beta z)`, where `x,z` are in `um` and `beta` is in `rad/um`. At each
interface, `E_y,dE_y/dx` (TE) or `H_y,n^-2 dH_y/dx` (TM) are continuous, and
the bound fields obey `decay as |x| -> infinity`. The analytic boundary is
therefore evanescent decay; the finite `[-4,4] um` quadrature window uses no
PML. Each real scalar profile is phase-fixed positive at x=0. TE and TM use
separate unit-L2 conventions, which are not electromagnetic power and must not
be compared through a Poynting-power sign. The centred TE Gaussian has width
`0.4 um`; sampling is `0.0025 um`, quadrature order is 8, and root tolerance is
`1e-12`.

### Stage 2 — Solve and calculate the allowed modes

The accepted analytic roots are TE0 `n_eff=1.7979471001124276`,
`beta=7.2882805177500325 rad/um`, `u=0.8877591934710543`,
`w=1.0910194114505452`, and TM0 `n_eff=1.7125472807422166`. The independent
scalar FEM check differs from the analytic TE value by
`1.7436510122426085e-06`; its maximum eigenpair residual is
`1.3136292933658674e-12`. All 23 recorded acceptance decisions pass.

### Stage 3 — Define the photon and calculate its amplitudes

The TE0 complex amplitude is `0.9719981326938862+0j`, giving guided
probability `0.9447803699604017`. The radiation-or-unrepresented remainder is
`0.05521963003959829`, material absorption is zero, reflection is not modelled,
and the probability-closure error is zero.

### Stage 4 — Generate the required pictures

Accepted artifacts:

- [geometry](../../../assets/experiments/ch01/slab/1b_geometry.png)
- [allowed modes](../../../assets/experiments/ch01/slab/1b_allowed_modes.png)
- [photon projection](../../../assets/experiments/ch01/slab/1b_photon_projection.png)
- [spatial amplitude](../../../assets/experiments/ch01/slab/1b_spatial_amplitude.png)
- [parameter sweeps](../../../assets/experiments/ch01/slab/1b_parameter_sweeps.png)
- [convergence](../../../assets/experiments/ch01/slab/1b_convergence.png)
- [accepted JSON](../../../assets/experiments/ch01/slab/1b_results.json)
- [field arrays](../../../assets/experiments/ch01/slab/1b_fields.npz)

Reproduce from this directory with `python run_1b.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/slab --profile production`.

### Stage 5 — Study parameters and determine function

Production executed the stored half-width, core-index, cladding-index,
wavelength, source-width, and source-offset sweeps, plus root, grid, domain,
quadrature, and spectral-sampling convergence checks. The accepted centre case
reproduces every frozen analytic target within its predeclared tolerance.

Still planned / non-goals: no PML leakage, material loss, interface reflection,
or 2B scattering is inferred from this uniform, lossless slab calculation.
