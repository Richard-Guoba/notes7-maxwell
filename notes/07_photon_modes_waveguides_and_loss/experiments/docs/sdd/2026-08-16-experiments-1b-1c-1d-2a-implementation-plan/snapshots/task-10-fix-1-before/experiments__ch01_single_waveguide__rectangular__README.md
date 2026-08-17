# Experiment 1C — rectangular dielectric waveguide

See the [five-stage experiment record](../../../notes_experiment.md).

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless rectangular core is `0.66 um` by `0.3 um`, with core
index `2.0`, cladding index `1.44`, and vacuum wavelength `1.55 um`. The
full-vector FEM domain is `[-2,2] x [-2,2] um`, the accepted mesh scale is
`0.75`, the element order is 1, and six candidate modes are requested. The
source is a centred unit-power Gaussian with waists `0.45 um` and `0.3 um`
and Jones vector `(1+0j, 0+0j)`.

### Stage 2 — Solve and calculate the allowed modes

The accepted mesh has 6,672 triangles. The principal quasi-TE mode has
`n_eff=1.5129597347474177`, `beta=6.133036371431807 rad/um`, TE fraction
`0.9919128126615334`, effective area `1.1341841185790327 um^2`, and core
confinement `0.44963601625357397`. Its power error is zero and algebraic
residual is `8.007260468247265e-14`. Mesh, domain, and order drifts are
`4.37914619384472e-05`, `2.35886568482613e-05`, and
`8.31261564362418e-05`; all seven acceptance gates pass.

### Stage 3 — Define the photon and calculate its amplitudes

The principal complex amplitude is `0.9649105305820311+0j`; the retained
guided probability is `0.9310523322653209`, the radiation-or-unrepresented
remainder is `0.06894766773467909`, and closure error is zero. The remainder
is unrepresented source probability, not propagation loss.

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
