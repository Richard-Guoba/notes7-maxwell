# Experiment 1C — rectangular dielectric waveguide

See the [five-stage experiment record](../../../notes_experiment.md).

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless rectangular core is `0.66 um` by `0.3 um`, with core
index `2.0`, cladding index `1.44`, and vacuum wavelength `1.55 um`. The
full-vector problem is `curl(mu_r^-1 curl(E)) - k_0^2 epsilon_r E = 0` with
`E(x,y,z) = e(x,y) exp(+i beta z)`. Tangential E and H are continuous at both
material interfaces. The `[-2,2] x [-2,2] um` window uses the solver's natural
finite-domain boundary and no PML, so no open-boundary leakage is inferred.
The accepted mesh scale is `0.75`, element order is 1, and six candidate modes
are requested. Fields use `E` in `V/m`, `H` in `A/m`, `beta` in `rad/um`, and
longitudinal Poynting density in `W/um^2`. Forward modes have `beta > 0` and
are normalized by `P = 0.5 Re integral (E x H*) dot zhat dA = +1 W`; their
remaining phase is fixed so the stored phase-reference integral is positive
real. The source is a centred `+1 W` Gaussian with waists `0.45 um` and
`0.3 um` and Jones vector `(1+0j, 0+0j)`.

### Stage 2 — Solve and calculate the allowed modes

The accepted mesh has 6,672 triangles. The principal quasi-TE mode has
`n_eff=1.5129597347474177`, `beta=6.133036371431807 rad/um`, TE fraction
`0.9919128126615334`, effective area `1.1341841185790327 um^2`, and core
confinement `0.44963601625357397`. Its power error is zero and algebraic
residual is `8.007260468247265e-14`. Mesh, domain, and order drifts are
`4.37914619384472e-05`, `2.35886568482613e-05`, and
`8.31261564362418e-05`; all seven acceptance gates pass.

### Stage 3 — Define the photon and calculate its amplitudes

The retained complex amplitudes are `0.9649105305820311+0j` for the principal
quasi-TE mode and `1.5402094977435963e-05+0j` for the retained quasi-TM mode,
with probabilities `0.9310523320280968` and `2.372245296939581e-10`. The
complete ledger is source power `1.0000000000000004 W`, guided probability
`0.9310523322653209`, radiation-or-unrepresented probability
`0.06894766773467909`, and closure error is zero. The remainder is
unrepresented source probability, not propagation loss.

### Stage 4 — Generate the required pictures

Accepted artifacts:

- [geometry](../../../assets/experiments/ch01/rectangular/1c_geometry.png)
- [mode components](../../../assets/experiments/ch01/rectangular/1c_mode_components.png)
- [intensity and Poynting flux](../../../assets/experiments/ch01/rectangular/1c_intensity_poynting.png)
- [photon projection](../../../assets/experiments/ch01/rectangular/1c_photon_projection.png)
- [parameter sweeps](../../../assets/experiments/ch01/rectangular/1c_parameter_sweeps.png)
- [convergence](../../../assets/experiments/ch01/rectangular/1c_convergence.png)
- [accepted JSON](../../../assets/experiments/ch01/rectangular/1c_results.json)
- [field arrays](../../../assets/experiments/ch01/rectangular/1c_fields.npz)
- [Gmsh mesh](../../../assets/experiments/ch01/rectangular/1c_mesh.msh)

Reproduce from this directory with `python run_1c.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/rectangular --profile production`.

### Stage 5 — Study parameters and determine function

Production executed the stored width, height, wavelength, horizontal-source-
offset, and source-polarization sweeps, plus mesh, domain, and order studies.
The accepted baseline is a strongly quasi-TE, power-normalized bound mode.

Still planned / non-goals: no PML leakage, material loss, interface reflection,
or 2B scattering is inferred. The nondispersive, lossless uniform cross-section
does not measure those channels.
