# Experiment 1D — triangular dielectric waveguide

See the [five-stage experiment record](../../../notes_experiment.md).

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted sharp triangular core has base `0.8 um`, height `0.5 um`, zero
orientation, zero nominal corner radius, core index `2.0`, cladding index
`1.44`, and vacuum wavelength `1.55 um`. The full-vector problem is
`curl(mu_r^-1 curl(E)) - k_0^2 epsilon_r E = 0` with
`E(x,y,z) = e(x,y) exp(+i beta z)` and tangential E and H are continuous on
all three facets. The stored exact vertices lie in `um`; the
`[-2,2] x [-2,2] um` window uses the solver's natural finite-domain boundary
and no PML, so the result makes no leakage claim. The accepted mesh scale is
`0.75` and element order is 1. Fields use `V/m` and `A/m`, `beta` uses
`rad/um`, and Poynting density uses `W/um^2`. Forward modes have `beta > 0`
and satisfy `P = 0.5 Re integral (E x H*) dot zhat dA = +1 W`; the remaining
phase is fixed so the stored phase-reference integral is positive real. The
centred `+1 W` Gaussian has waists `0.45 um` and `0.3 um` and Jones vector
`(1+0j, 0+0j)`.

### Stage 2 — Solve and calculate the allowed modes

The accepted mesh has 4,628 triangles. The principal quasi-TE mode has
`n_eff=1.5055011144291677`, `beta=6.10280160137022 rad/um`, TE fraction
`0.9873625516830076`, effective area `1.2804907019654288 um^2`, and core
confinement `0.40669750989076026`. Its power error is zero and its algebraic
residual is `7.59773003697319e-14`. Mesh, domain, and order drifts are
`0.0002070075058349108`, `3.909110936795024e-05`, and
`0.0004379441249200422`; all seven acceptance gates pass. The sharp and
rounded corner areas are `0.2`, `0.19909011904469595`, and
`0.19431324402934963 um^2`; pointwise corner convergence is not claimed.

### Stage 3 — Define the photon and calculate its amplitudes

The accepted complex coefficients are `0.9398660717859384+0j` for the
principal quasi-TE mode and `-0.0008642937795172979+0j` for the retained
quasi-TM mode, with probabilities `0.8833482328943307` and
`7.470037373122954e-07`. Their retained guided probability is
`0.883348979898068`; the complete ledger has source power
`1.0000000000000004 W`, radiation-or-unrepresented probability
`0.116651020101932`, and the closure error is zero. This remainder is not
propagation attenuation or material loss.

### Stage 4 — Generate the required pictures

Accepted artifacts:

- [geometry](../../../assets/experiments/ch01/triangular/1d_geometry.png)
- [mode components](../../../assets/experiments/ch01/triangular/1d_mode_components.png)
- [intensity and Poynting flux](../../../assets/experiments/ch01/triangular/1d_intensity_poynting.png)
- [photon projection](../../../assets/experiments/ch01/triangular/1d_photon_projection.png)
- [corner and parameter sweeps](../../../assets/experiments/ch01/triangular/1d_corner_parameter_sweeps.png)
- [convergence](../../../assets/experiments/ch01/triangular/1d_convergence.png)
- [accepted JSON](../../../assets/experiments/ch01/triangular/1d_results.json)
- [field arrays](../../../assets/experiments/ch01/triangular/1d_fields.npz)
- [Gmsh mesh](../../../assets/experiments/ch01/triangular/1d_mesh.msh)

The convergence figure shows the accepted final mesh, domain, and order
`n_eff` drifts as dimensionless quantities against their common strict
`1e-3` threshold.

Reproduce from this directory with `python run_1d.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/triangular --profile production`.

### Stage 5 — Study parameters and determine function

Production executed the stored base-width, height, corner-radius, orientation,
and horizontal-source-offset sweeps, plus mesh, domain, and order studies. The
near-area comparison is not an equal-geometry or fabricability claim.

Still planned / non-goals: no PML leakage, material loss, interface reflection,
or 2B scattering is inferred. Pointwise corner-field convergence also remains
outside the accepted claim.
