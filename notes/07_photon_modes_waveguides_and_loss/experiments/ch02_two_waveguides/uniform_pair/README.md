# Experiment 2A — uniform pair of straight waveguides

See the [five-stage experiment record](../../../notes_experiment.md).

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted pair contains two `0.66 um` by `0.3 um` 1C-derived cores with
edge gap `0.3 um`, core index `2.0`, cladding index `1.44`, and vacuum
wavelength `1.55 um`. The common full-vector problem is
`curl(mu_r^-1 curl(E)) - k_0^2 epsilon_r E = 0` with
`E(x,y,z) = e(x,y) exp(+i beta z)`; tangential E and H are continuous at both
core boundaries. The `[-2.5,2.5] x [-2,2] um` window uses the solver's natural
finite-domain boundary and no PML, so this uniform eigenproblem makes no
finite-junction or leakage claim. The accepted mesh scale is `0.75`, element
order is 1, and eight modes are requested. Fields use `V/m` and `A/m`, `beta`
uses `rad/um`, and forward modes have `beta > 0` with
`P = 0.5 Re integral (E x H*) dot zhat dA = +1 W`; each phase is fixed so the
stored phase-reference integral is positive real. Mirror overlap fixes the
signed even/odd parity labels. The quasi-TE input is localized in guide A with
amplitudes `(1+0j, 0+0j)`.

### Stage 2 — Solve and calculate the allowed modes

The accepted mesh has 7,078 triangles. The even and odd global modes have
`n_eff=1.4763795150556487` and `1.5429124100224565`, propagation constants
`beta=5.984752307624888+0j rad/um` and `6.254454570914932+0j rad/um`, and
mirror overlaps `0.9996668970401745` and `-0.9998649820073944`. Both carry
`1+0j W`; their power errors are zero and their algebraic residuals are
`6.061903213817046e-14` and `5.360729906485363e-14`. The isolated-guide effective
indices differ by `3.3593891934913245e-07`, and the accepted isolated-to-1C difference
is `8.540017137459444e-05`. Mesh, domain, and order drifts are
`0.0002646480995671663`, `0.0001978415052967808`, and
`0.0005884361415686712`; all ten top-level acceptance gates pass.

### Stage 3 — Define the photon and calculate its amplitudes

The localized model gives `kappa=0.13485113164506213 rad/um`,
`L_50:50=5.824186670265941 um`, and symmetric full-transfer length
`11.64837334053188 um`. Gram deviation is `1.0829476385133901e-06`, the
two-state FEM-basis residual is `1.72060903636825e-08`, and the stored
full-global/reduced discrepancy is `7.857993049551866e-07`; every localized
gate passes. The accepted localized input coefficients are `1+0j` in guide A
and `0+0j` in guide B, with probabilities `1` and `0`. In the stored
`[even,odd]` row order, the two localized-basis columns are
`(0.707107114265717+0j,0.7071069895815031+0j)` and
`(-0.707106448107636+0j,0.7071065727919454+0j)`. The full channel ledger is
desired-guide power `1.0`, unwanted-guided power `0.0`,
leaky-or-radiative probability `0.0`, absorption `0.0`, numerical residual
`0.0`, and closure `1.0`.

### Stage 4 — Generate the required pictures

Accepted artifacts:

- [geometry](../../../assets/experiments/ch02/uniform_pair/2a_geometry.png)
- [global supermodes](../../../assets/experiments/ch02/uniform_pair/2a_global_supermodes.png)
- [localized basis](../../../assets/experiments/ch02/uniform_pair/2a_localized_basis.png)
- [transfer](../../../assets/experiments/ch02/uniform_pair/2a_transfer.png)
- [gap and wavelength sweeps](../../../assets/experiments/ch02/uniform_pair/2a_gap_wavelength_sweeps.png)
- [convergence](../../../assets/experiments/ch02/uniform_pair/2a_convergence.png)
- [accepted JSON](../../../assets/experiments/ch02/uniform_pair/2a_results.json)
- [field arrays](../../../assets/experiments/ch02/uniform_pair/2a_fields.npz)
- [Gmsh mesh](../../../assets/experiments/ch02/uniform_pair/2a_mesh.msh)

Reproduce from this directory with `python run_2a.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch02/uniform_pair --profile production`.

### Stage 5 — Study parameters and determine function

Production executed the stored edge-gap, width-mismatch, wavelength, and
relative-phase sweeps plus mesh, domain, and order studies. At width mismatch
`-0.04 um`, `delta=0.01643372211344518 rad/um` and maximum transfer is
`0.9864099018026289`; at `+0.04 um`, `delta=-0.016053566188150015 rad/um`
and maximum transfer is `0.9849678096681519`. Neither detuned case is assigned
a fictitious full-transfer length.

Still planned / non-goals: no PML leakage, material loss, interface reflection,
or finite-device 2B scattering is inferred from this uniform-pair eigenproblem.
