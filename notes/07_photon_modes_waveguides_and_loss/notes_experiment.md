# Waveguide and Beam-Splitter Simulation Experiments

This document is the executable companion to [notes.md](notes.md). The main
note defines photon states, Maxwell channels, occupation amplitudes, guided and
radiation modes, two-guide supermodes, and loss. This file records how those
objects will be calculated for increasingly complicated geometries.

The progression is:

1. **Chapter 1 — one straight waveguide:** circular, slab, rectangular, and
   triangular cross-sections, followed by controlled parameter sweeps.
2. **Chapter 2 — two waveguides:** an infinite uniform pair first, followed by
   a finite straight directional coupler with input and output ports.
3. **Chapter 3 — new beam-splitter structures:** replace the conventional
   coupling region while preserving the declared port and scattering workflow.

An experiment is not complete merely because equations have been written. It
must have executable code or a reproducible solver project, numerical data,
field figures, photon-amplitude figures, and convergence evidence.

# Common five-stage protocol

This protocol applies to every geometry in Chapters 1–3. It is stated here,
before the individual chapters, so each experiment can follow the same
equation-to-picture workflow.

## Global notation and conventions

- \(z\) is the nominal propagation direction; \(x,y\) are transverse
  coordinates.
- \(\lambda_0\) is the vacuum wavelength,
  \(k_0=2\pi/\lambda_0\), and \(\omega=2\pi c/\lambda_0\).
- The geometry and materials are represented by
  \(\varepsilon(\mathbf r;\mathbf p)\) and
  \(\mu(\mathbf r;\mathbf p)\).
- \(\mathbf p\) is a design-parameter vector. For a circular guide it could be
  \(\mathbf p=(a,n_{\rm core},n_{\rm clad},\lambda_0)\). For a coupler it could
  be \(\mathbf p=(w,h,g,L,R_{\rm bend})\). It is not momentum or probability.
- \(\mathbf e_m,\mathbf h_m\) are Maxwell mode profiles. The label \(m\)
  identifies a channel; it is not an occupation amplitude.
- \(\beta_m\) is the propagation constant of a mode in a longitudinally
  uniform section.
- \(f_m(\omega)\) is the photon occupation amplitude in channel \(m\) at
  frequency \(\omega\).
- In the scalar teaching convention,

  \[
  c_m(\omega)
  =\int_A\mathbf e_m^*(x,y;\omega)\cdot
  \mathbf E_{\rm in}(x,y;\omega)\,dA,
  \qquad
  f_m(\omega)=c_m(\omega)f_{\rm source}(\omega).
  \]

  Final full-vector calculations must use the solver's declared power or
  reciprocity normalization involving both \(\mathbf E\) and \(\mathbf H\).
- In a uniform guide, the spacetime photodetection amplitude is reconstructed
  as

  \[
  \boldsymbol\psi(\mathbf r,t)
  =\sum_m\int d\omega\,
  \mathcal E_m(\omega)f_m(\omega)
  \mathbf e_m(x,y;\omega)
  e^{i\beta_m(\omega)z-i\omega t}.
  \]

  The factor \(\mathcal E_m\) must match the mode normalization and photon-state
  convention.

## Required artifact structure

The following folders will be created as the experiments are implemented:

```text
experiments/
  ch01_single_waveguide/
    circular/
    slab/
    rectangular/
    triangular/
  ch02_two_waveguides/
    uniform_pair/
    finite_directional_coupler/
  ch03_new_structures/
assets/
  experiments/
    ch01/
    ch02/
    ch03/
```

Each geometry folder must eventually contain:

- executable source code, or a solver project plus an export script;
- a machine-readable parameter file including units;
- numerical mode data containing complex \(\mathbf E,\mathbf H\),
  \(\beta_m\), \(n_{{\rm eff},m}\), and normalization metadata;
- photon-projection data containing complex \(c_m(\omega)\) and
  \(f_m(\omega)\);
- a verification report recording mesh, domain, boundary, and solver
  convergence;
- generated figures saved under the matching `assets/experiments/` folder.

## Five-stage workflow

Every geometry in Chapters 1–3 must follow the same five stages. Each stage has
one primary question and one required output:

| Stage | Primary question | Required output |
|---|---|---|
| 1. Equation and conditions | What precise Maxwell problem is being solved? | Complete equations, material field, geometry, boundary conditions, parameters |
| 2. Allowed modes | Which physical solutions does that problem permit? | \(\mathbf e_m,\mathbf h_m,\beta_m,n_{{\rm eff},m}\), classification and convergence |
| 3. Photon | Which allowed channels does the prepared photon occupy? | Complex \(c_m(\omega)\), \(f_m(\omega)\), and reconstructed \(\boldsymbol\psi\) |
| 4. Pictures | What must be visible to interpret and verify the result? | Geometry, fields, amplitudes, probability and convergence figures |
| 5. Parameter study and function | How do physical and operating parameters change the device? | Controlled sweeps, dependent recalculations, function metrics, optimization and tolerance results |

### Stage 1 — Present the complete equation and conditions

#### 1.1 Define the material and geometry

Specify the complete parameter vector \(\mathbf p\), units, and piecewise fields

\[
\varepsilon(x,y;\mathbf p)
=\varepsilon_0\varepsilon_r(x,y;\mathbf p),
\qquad
\mu(x,y;\mathbf p)
=\mu_0\mu_r(x,y;\mathbf p).
\]

Record core, cladding and substrate materials; every geometric dimension;
vacuum wavelength or frequency; polarization assumptions; material dispersion;
and absorption.

#### 1.2 State the complete Maxwell equation

Begin with the time-harmonic Maxwell equations using the convention
\(e^{-i\omega t}\):

\[
\nabla\times\mathbf E=i\omega\mu\mathbf H,
\qquad
\nabla\times\mathbf H=-i\omega\varepsilon\mathbf E,
\]

\[
\nabla\cdot(\varepsilon\mathbf E)=0,
\qquad
\nabla\cdot(\mu\mathbf H)=0
\]

in source-free regions. Equivalently,

\[
\nabla\times\mu^{-1}\nabla\times\mathbf E
=\omega^2\varepsilon\mathbf E.
\]

For a longitudinally uniform guide, declare

\[
\mathbf E_m(\mathbf r;\omega)
=\mathbf e_m(x,y;\omega)e^{i\beta_mz},
\qquad
\mathbf H_m(\mathbf r;\omega)
=\mathbf h_m(x,y;\omega)e^{i\beta_mz}.
\]

State explicitly whether the calculation fixes \(\omega\) and solves for
\(\beta_m\), fixes \(\beta\) and solves for \(\omega_m\), or solves a driven
scattering problem. Chapter 1 normally fixes \(\omega\) and solves for
\(\beta_m\).

#### 1.3 State every condition

Include all conditions used by the analytic or numerical problem:

- continuity of tangential \(\mathbf E\) and \(\mathbf H\) at dielectric
  interfaces;
- continuity of normal \(\mathbf D\) and \(\mathbf B\) when there is no free
  surface charge or current;
- regularity at a centre or symmetry axis;
- exponential decay at infinity for a bound mode;
- PML or radiation conditions for a truncated numerical domain;
- symmetry-plane conditions, when used;
- normalization convention and reference plane.

Any scalar approximation must state which field component is solved and which
full-vector effects it omits.

<details>
<summary>Why Stage 1 is necessary</summary>

Maxwell's differential equation alone does not define one problem. The
permittivity field defines the physical structure, while boundary, regularity,
symmetry and normalization conditions select the admissible solutions and fix
their interpretation. Writing these items first prevents a numerical boundary
mode, PML mode or differently normalized field from being mistaken for a
physical guided mode.

</details>

### Stage 2 — Solve and calculate the allowed modes

#### 2.1 Select the solver

Use the least complicated adequate method:

- separation of variables and bracketed root finding for circular or slab
  scalar baselines;
- scalar finite differences as an intermediate check;
- full-vector FDE or FEM for rectangular, triangular, high-index-contrast or
  polarization-sensitive guides;
- driven FEM, EME or FDTD when reflection and radiation must be separated.

Record software version, mesh or grid, computational domain, PML, eigensolver
tolerance and number of requested modes.

#### 2.2 Calculate the modal quantities

For every accepted mode, export

\[
\beta_m(\omega),\qquad
n_{{\rm eff},m}(\omega)=\frac{\beta_m}{k_0},\qquad
\mathbf e_m(x,y;\omega),\qquad
\mathbf h_m(x,y;\omega).
\]

Classify its polarization, symmetry or azimuthal order, radial order and
bound/leaky/radiation character.

#### 2.3 Normalize and validate

Use the solver's declared power normalization for final vector results. Check:

- appropriate interface continuity;
- decay in the cladding;
- \(n_{\rm clad}<\operatorname{Re}n_{{\rm eff},m}<n_{\rm core}\) for an
  ordinary bound dielectric mode;
- orthogonality under the declared inner product;
- stability under mesh, domain and PML refinement;
- agreement with an analytic baseline when available.

Reject numerical boundary and PML modes.

#### 2.4 Normalize non-Hermitian and leaky modes with the solver's reciprocity product

For a lossy or open-boundary eigenproblem, distinguish right modes

\[
\mathbf u_m^R=(\mathbf E_m^R,\mathbf H_m^R)
\]

from the corresponding adjoint or left modes \(\mathbf u_m^L\). Use the
solver's documented reciprocity or biorthogonal product, not a universal
component formula:

\[
\langle\mathbf u_m^L,\mathbf u_n^R\rangle_R
=N_m\delta_{mn},
\qquad
c_m=\frac{\langle\mathbf u_m^L,\mathbf u_{\rm in}\rangle_R}{N_m}.
\]

Export the actual product, the adjoint material and boundary/PML conditions,
and every \(N_m\). Because lossy or leaky right modes need not be orthogonal,
\(|c_m|^2\) is not automatically modal power or probability. Reconstruct the
total electric and magnetic fields and calculate physical longitudinal power
including all modal cross terms:

\[
P_z=\frac12\operatorname{Re}\int_A
(\mathbf E\times\mathbf H^*)\cdot\hat{\mathbf z}\,dA.
\]

Use the driven-device channel ledger to assign material absorption,
radiation, reflection, and other physical loss. With the convention
\(e^{-i\omega t}e^{i\beta z}\), a passive forward-decaying mode has
\(\operatorname{Im}\beta\ge0\); verify that sign against the solver and record
the result for every lossy/leaky calculation.

<details>
<summary>Why Stage 2 is separate from the photon calculation</summary>

The eigenproblem determines the channels that the structure makes available.
It does not determine which channels are occupied by a prepared photon.
Allowed mode profiles \(\mathbf e_m,\mathbf h_m\) and photon coefficients
\(f_m\) are therefore calculated in different stages.

</details>

### Stage 3 — Define the photon and calculate its amplitudes

#### 3.1 Define the prepared photon

At a declared reference plane, specify

\[
f_{\rm source}(\omega),\qquad
\mathbf E_{\rm in}(x,y;\omega),\qquad
\mathbf H_{\rm in}(x,y;\omega).
\]

Record spatial waist, centre offset, polarization, spectral bandwidth and
spectral phase. If the photon is already prepared in a guided mode, state that
explicitly.

#### 3.2 Project onto the allowed modes

For scalar validation,

\[
c_m(\omega)
=\int_A\mathbf e_m^*(x,y;\omega)\cdot
\mathbf E_{\rm in}(x,y;\omega)\,dA.
\]

For final vector results, use the solver's power-normalized mode-overlap
operation involving both \(\mathbf E\) and \(\mathbf H\). Then calculate

\[
f_m(\omega)=c_m(\omega)f_{\rm source}(\omega).
\]

For lossy or leaky modes, use the left/right coefficient and reconstructed-
field power rule from Stage 2.4; neither one coefficient magnitude nor a sum
of \(|c_m|^2\) is automatically a physical power ledger.

Do not automatically call

\[
1-\sum_{m\in{\rm retained\ guided}}|c_m|^2
\]

reflection. It is only the complement of the retained guided subspace unless a
driven scattering calculation separates reflected and radiation channels.

#### 3.3 Reconstruct the spacetime amplitude

For a finite frequency grid, evaluate

\[
\boldsymbol\psi(\mathbf r,t)
=\sum_m\int d\omega\,
\mathcal E_m(\omega)f_m(\omega)
\mathbf e_m(x,y;\omega)
e^{i\beta_m(\omega)z-i\omega t}.
\]

Retain the complex amplitude and distinguish it from the idealized detection
density \(|\boldsymbol\psi|^2\).

<details>
<summary>Why the source must be defined after solving the modes</summary>

The same waveguide supports the same allowed Maxwell modes for many different
sources. Changing source position, waist, polarization or spectrum changes
\(c_m\) and \(f_m\), but does not change the source-free modal basis. This
separation lets one waveguide solution be reused for many photon preparations.

</details>

### Stage 4 — Generate the required pictures

#### 4.1 Geometry and material picture

- Plot \(\varepsilon_r\) or \(n\).
- Draw every material boundary.
- Label core, cladding, substrate and waveguide position.
- Include axes and physical units.

#### 4.2 Allowed-mode pictures

- Plot every retained mode on the geometry.
- For vector modes, include relevant \(E_x,E_y,E_z,H_x,H_y,H_z\) components.
- Plot \(|\mathbf E|^2\) and at least one phase-sensitive quantity.
- Show enough cladding to display the evanescent tail.

#### 4.3 Photon pictures

- Overlay the prepared transverse amplitude and mode profiles with the
  waveguide boundary.
- Plot \(|c_m|^2\) for retained modes.
- Plot \(\arg c_m\) when several complex amplitudes are present.
- Show guided, reflected, radiation and absorption contributions only when
  they have been calculated distinctly.
- Plot \(|\boldsymbol\psi(\mathbf r,t)|^2\) for a finite-bandwidth wavepacket.

#### 4.4 Numerical-verification pictures

- Plot eigenvalue and overlap convergence versus mesh or grid.
- Compare domains and PML settings.
- Use identical axes and colour scales for direct geometry comparisons.

Every two-dimensional field plot requires a colour bar. Every curve requires a
legend. The title or caption must state the field quantity, wavelength,
geometry parameters and mode label.

<details>
<summary>Why geometry overlays and phase-sensitive pictures are mandatory</summary>

A field image without the material boundary cannot show whether the field is
inside the core, in its evanescent tail or near a numerical boundary.
Intensity alone also removes sign and phase, which are essential for mode
orthogonality, interference and later beam-splitter calculations.

</details>

### Stage 5 — Study parameters and determine function

#### 5.1 Separate parameter classes

| Parameter class | What it changes | Required action |
|---|---|---|
| Device parameters | The Maxwell operator or finite device | Solve modes or driven fields again |
| Photon/source parameters | Which existing channels are populated | Recalculate projection or apply the existing scattering matrix |
| Numerical parameters | Approximation accuracy | Repeat as a convergence test |

Device parameters include geometry, materials, wavelength-dependent material
models, and finite-device layout. A device change requires fresh mode
enumeration or a new driven Maxwell solve. Photon/source changes normally
reuse the accepted modal basis or scattering matrix and repeat the projection.
Numerical changes establish convergence; they do not define a new physical
case.

Wavelength/frequency has two distinct roles. It is part of the device-response
grid, so modes or scattering data must be recomputed at every new frequency.
It is also the photon carrier/spectrum, which may weight already solved
response data without a new Maxwell solve only where that accepted frequency
grid already exists.

#### 5.2 Establish a baseline

An implemented experiment requires one fully specified numerical baseline and
its evidence: versioned device, photon/source, and numerical parameter sets;
complex modal or scattering data; the convergence decision; and the complete
loss ledger. A planned experiment whose platform is not selected may instead
show a complete baseline gate rather than invent material or geometry values.
No solve, sweep, result, optimization, or completion claim is accepted until
that gate has been satisfied by a versioned parameter file. Baseline outputs
must include complex amplitudes and phases, not only powers.

#### 5.3 Perform controlled sweeps

Sweep one physical or source parameter at a time while all other physical,
source, and numerical controls remain fixed. Use selected two-parameter maps
only where an interaction matters. After every device-parameter change,
enumerate modes again before projecting the source or evaluating the device.
Record controlled cases, recalculation action, and required outputs for each
sweep; label planned cases as planned rather than reporting them as results.

#### 5.4 Determine function and robustness

For each operating point, report the intended function with its declared
optimization target and physical constraints. Separate radiation, reflection,
unwanted guided conversion, and absorption ledgers. Report bandwidth and test
fabrication and material tolerances before making a robustness claim.

<details>
<summary>General reasoning and executable sweep algorithm</summary>

A physical device parameter changes the Maxwell operator or the finite
structure, so previously accepted eigenmodes or driven fields cannot be
silently reused. A source parameter changes the coefficients assigned to the
existing channels; it normally needs a new complex projection or application
of the existing \(S(\omega)\), not another source-free solve. Numerical
parameters probe approximation error and must be varied without changing the
physical or source case.

For each declared sweep, execute the following algorithm:

1. Load the validated baseline and declare the varied parameter, its units,
   its values, fixed controls, target metric, and acceptance criteria.
2. If the value changes the device, rebuild the material/device model, solve
   and classify the modes or driven fields, and repeat the declared numerical
   convergence checks.
3. If it changes only the source, reuse only accepted modes or the accepted
   scattering matrix, then calculate complex \(c_m\), \(f_m\), or output
   amplitudes including phase.
4. Evaluate the target metric and independently ledger radiation, reflection,
   unwanted guided conversion, and absorption; retain any unresolved residual
   as a numerical diagnostic.
5. Export parameters, complex data, figures, and pass/fail status. For a
   two-parameter map, repeat the same controlled procedure at every grid
   point and state why the interaction was selected.

Optimization may rank already computed cases only against declared targets and
constraints. Tolerance and bandwidth results require their own completed,
converged cases; proposed sweeps are implementation plans, not measurements.

</details>

### Reproducibility record

After all five stages, record the parameter set, software and version, command
used to run the model, runtime, convergence result, data paths, figure paths
and concise physical interpretation. No parameter may exist only inside a GUI.

# Chapter 1 — Straight one-waveguide experiments

## 1.1 Purpose

Chapter 1 establishes the staged calculation chain

\[
\boxed{
\varepsilon(\mathbf r;\mathbf p)
\longrightarrow
\{\mathbf e_m,\mathbf h_m,\beta_m\}
\longrightarrow
\{c_m,f_m\}
\longrightarrow
\boldsymbol\psi(\mathbf r,t)
}
\]

for a longitudinally uniform waveguide. Only after this works for one guide
will it be reused for two-guide and new-structure calculations.

## 1.2 Experiment 1A — circular dielectric waveguide

### Stage 1 — Present the complete equation and conditions

The first round-waveguide model is an infinite, straight circular dielectric
core of radius \(a\):

\[
n(r)=
\begin{cases}
n_1,&0\le r<a,\\
n_2,&r>a,
\end{cases}
\qquad n_1>n_2,\qquad \mu_r=1.
\]

Use the declared parameter set

\[
a=4.1\ \mu{\rm m},\qquad
n_1=1.450,\qquad
n_2=1.444,\qquad
\lambda_0=1.55\ \mu{\rm m}.
\]

![Experiment 1A circular-waveguide material field and core boundary](assets/experiments/ch01/circular/1a_geometry.png)

<details>
<summary>How to read the geometry figure</summary>

- \(x\) and \(y\), in \(\mu{\rm m}\), are the two transverse coordinates. The
  waveguide propagates perpendicular to this cross-section, along \(z\).
- \(r=\sqrt{x^2+y^2}\) is distance from the waveguide centre.
- \(a=4.1\,\mu{\rm m}\) is the core radius. The black circle and the red dashed
  line both mark the material interface \(r=a\).
- \(n(x,y)\), or equivalently \(n(r)\), is the prescribed refractive-index
  field. It is an input to Maxwell's equation, not a solved field.
- Orange denotes the core, \(n_1=n_{\rm core}=1.450\). Blue denotes the
  cladding, \(n_2=n_{\rm clad}=1.444\).
- The right panel is a radial cut through the same two-dimensional material
  map. The vertical jump is the discontinuity in \(n(r)\) at \(r=a\).
- \(\lambda_0=1.55\,\mu{\rm m}\), shown in the header, is the prescribed vacuum
  wavelength used to calculate \(k_0=2\pi/\lambda_0\).

This figure defines the problem geometry and material input. It does not yet
show a solved electromagnetic mode.

</details>

Begin with the weak-guidance scalar LP approximation because it gives a
transparent radial calculation. Later compare scalar LP\(_{01}\) with the
exact full-vector HE\(_{11}\) solution; these labels must not be treated as
identical theories.

For the axisymmetric scalar field,

\[
\left[
\frac{1}{r}\frac{d}{dr}
\left(r\frac{d}{dr}\right)
+n^2(r)k_0^2-\beta^2
\right]\psi(r)=0.
\]

The scalar conditions are:

- \(\psi(r)\) is finite at \(r=0\);
- \(\psi(r)\to0\) as \(r\to\infty\);
- \(\psi\) and its radial derivative are continuous at \(r=a\) in this
  nonmagnetic scalar model;
- \(n_2k_0<\beta<n_1k_0\) for a bound guided solution;
- the radial normalization is
  \(2\pi\int_0^\infty|\psi(r)|^2r\,dr=1\).

<details>
<summary>Derivation: from the four Maxwell equations to this radial equation and its conditions</summary>

The displayed radial equation is **not obtained from Maxwell's equations
without assumptions**. The reduction has three levels:

1. the four source-free Maxwell relations give one **vector** wave equation;
2. weak guidance reduces that vector equation to an approximate **scalar**
   Helmholtz equation;
3. translational and rotational symmetry reduce the scalar equation to one
   radial ordinary differential equation.

#### A. From the four Maxwell relations to one vector equation

With the time convention \(e^{-i\omega t}\), no free charge and no free
current, Maxwell's equations are

\[
\nabla\times\mathbf E=i\omega\mu\mathbf H,
\qquad
\nabla\times\mathbf H=-i\omega\varepsilon\mathbf E,
\]

\[
\nabla\cdot(\varepsilon\mathbf E)=0,
\qquad
\nabla\cdot(\mu\mathbf H)=0.
\]

Take the curl of the first equation and use the second equation to eliminate
\(\mathbf H\). This gives

\[
\nabla\times\mu^{-1}\nabla\times\mathbf E
=\omega^2\varepsilon\mathbf E.
\]

This is still a vector equation for all components of \(\mathbf E\); it is
not yet the scalar radial equation. After \(\mathbf E\) is known,

\[
\mathbf H=\frac{1}{i\omega\mu}\nabla\times\mathbf E,
\]

so \(\mathbf H\) need not be solved as an independent unknown. Moreover,
taking the divergence of the curl equations recovers the two source-free
divergence constraints. Thus the four Maxwell relations have not been
discarded: two are used to form the wave equation, one field is recovered by
a curl, and the divergence relations act as constraints. At the dielectric
interface, the original Maxwell continuity conditions must still be imposed.

Inside either homogeneous region, \(\varepsilon\) and \(\mu\) are constant.
Using

\[
\nabla\times\nabla\times\mathbf E
=\nabla(\nabla\cdot\mathbf E)-\nabla^2\mathbf E
\]

and \(\nabla\cdot\mathbf E=0\) within that region gives

\[
\left(\nabla^2+n^2k_0^2\right)\mathbf E=0,
\qquad k_0=\frac{\omega}{c}.
\]

This componentwise Helmholtz form is valid inside each uniform material. The
dielectric interface is handled separately by boundary conditions; one must
not differentiate the discontinuous \(n(r)\) as though it were smooth.

#### B. Where the scalar approximation enters

Define the weak-guidance parameter

\[
\Delta=\frac{n_1^2-n_2^2}{2n_1^2}.
\]

When \(\Delta\ll1\), the longitudinal field components and the polarization
dependence of the transverse profile are small to leading order. A dominant
transverse component or envelope can then be represented by a scalar
\(\Psi\) satisfying

\[
\left(\nabla^2+n^2k_0^2\right)\Psi=0.
\]

Here \(\Psi\) is an approximate LP-mode envelope, not the entire electric or
magnetic vector field. Consequently LP\(_{01}\) is the weak-guidance scalar
counterpart of the exact vector HE\(_{11}\) family, not an identical field.

#### C. From the scalar Helmholtz equation to the radial equation

The guide is uniform along \(z\), so choose a propagation eigenfunction

\[
\Psi(r,\phi,z)=R(r)e^{i\ell\phi}e^{i\beta z}.
\]

The transverse Laplacian in cylindrical coordinates is

\[
\nabla_\perp^2
=\frac{1}{r}\frac{\partial}{\partial r}
  \left(r\frac{\partial}{\partial r}\right)
 +\frac{1}{r^2}\frac{\partial^2}{\partial\phi^2}.
\]

Substitution into the scalar Helmholtz equation, with
\(\partial_z^2e^{i\beta z}=-\beta^2e^{i\beta z}\) and
\(\partial_\phi^2e^{i\ell\phi}=-\ell^2e^{i\ell\phi}\), gives

\[
\left[
\frac{1}{r}\frac{d}{dr}\left(r\frac{d}{dr}\right)
-\frac{\ell^2}{r^2}+n^2(r)k_0^2-\beta^2
\right]R(r)=0.
\]

The scalar LP\(_{01}\) profile is axisymmetric, so \(\ell=0\). Writing
\(R(r)=\psi(r)\) produces exactly the equation used above:

\[
\left[
\frac{1}{r}\frac{d}{dr}\left(r\frac{d}{dr}\right)
+n^2(r)k_0^2-\beta^2
\right]\psi(r)=0.
\]

#### D. Why the nontrivial conditions have these forms

In the core, an oscillatory field requires

\[
n_1^2k_0^2-\beta^2>0,
\]

whereas exponential decay in the cladding requires

\[
\beta^2-n_2^2k_0^2>0.
\]

Together they give the bound-mode interval

\[
n_2k_0<\beta<n_1k_0.
\]

For \(\ell=0\), the two regional equations are Bessel equations. Regularity
at the centre removes the singular \(Y_0\) solution, while decay in the
cladding removes the growing \(I_0\) solution. Therefore the permitted form is

\[
\psi_{\rm core}=A J_0(ur/a),
\qquad
\psi_{\rm clad}=C K_0(wr/a),
\]

with

\[
u^2=a^2(n_1^2k_0^2-\beta^2),
\qquad
w^2=a^2(\beta^2-n_2^2k_0^2).
\]

Exact Maxwell theory requires continuity of the tangential \(\mathbf E\) and
\(\mathbf H\). Under the weak-guidance scalar reduction, these interface
conditions reduce to continuity of \(\psi\) and \(d\psi/dr\). Applying them at
\(r=a\) fixes \(C=A J_0(u)/K_0(w)\) and produces the eigenvalue equation

\[
u\frac{J_1(u)}{J_0(u)}
=w\frac{K_1(w)}{K_0(w)}.
\]

Only discrete roots of this equation are allowed modes. The normalization

\[
2\pi\int_0^\infty|\psi(r)|^2r\,dr=1
\]

then fixes the otherwise arbitrary scale \(A\). It is a convenient scalar
normalization for this baseline; the final vector calculation instead uses a
declared electromagnetic power or reciprocity normalization.

The essential limitation is therefore precise: the first reduction to a
vector wave equation is exact for the stated source-free problem, while the
replacement of the vector field by one scalar \(\psi\) depends on weak
guidance. The later full-vector calculation must check the error introduced by
that approximation.

</details>

### Stage 2 — Solve and calculate the allowed modes

<details>
<summary>Equations and definitions used to obtain the Stage 2 result</summary>

At the fixed vacuum wavelength, solve the scalar characteristic equation

\[
\boxed{
F(u)=
u\frac{J_1(u)}{J_0(u)}
-w(u)\frac{K_1(w(u))}{K_0(w(u))}=0
},
\qquad
w(u)=\sqrt{V^2-u^2},
\]

\[
V=k_0a\sqrt{n_1^2-n_2^2},
\qquad 0<u<V.
\]

Recover the propagation constant and effective index from each accepted root:

\[
\beta_m=
\sqrt{n_1^2k_0^2-\frac{u_m^2}{a^2}},
\qquad
n_{{\rm eff},m}=\frac{\beta_m}{k_0}.
\]

The quantity \(n_{{\rm eff},m}\) is not an additional material parameter. It
is a derived mode eigenvalue. Since the modal phase is
\(e^{i\beta_mz-i\omega t}\) and \(k_0=\omega/c\),

\[
\boxed{
n_{{\rm eff},m}
=\frac{\beta_m}{k_0}
=\frac{c\beta_m}{\omega}.
}
\]

It is the refractive index that a hypothetical uniform medium would require
to accumulate the same phase per unit length as this guided mode. For a bound
mode of the present step-index guide,

\[
n_2<n_{{\rm eff},m}<n_1.
\]

The corresponding normalized scalar mode is

\[
\psi_m(r)=
\begin{cases}
A_mJ_0(u_mr/a),&0\le r<a,\\[1mm]
A_m\dfrac{J_0(u_m)}{K_0(w_m)}K_0(w_mr/a),&r>a,
\end{cases}
\]

where \(A_m\) is fixed by

\[
2\pi\int_0^\infty|\psi_m(r)|^2r\,dr=1.
\]

This calculation has produced the scalar envelope \(\psi_m\), not yet the
complete vector Maxwell mode \(\mathbf e_m\). After choosing one of the two
approximately linear polarizations, the LP approximation constructs

\[
\boxed{
\mathbf e_{m,x}^{\rm LP}(x,y)
\approx\hat{\mathbf x}\,\psi_m(r),
\qquad
\mathbf e_{m,y}^{\rm LP}(x,y)
\approx\hat{\mathbf y}\,\psi_m(r).
}
\]

Thus \(\psi_m\) supplies the spatial profile, while
\(\hat{\mathbf x}\) or \(\hat{\mathbf y}\) supplies the polarization. The exact
HE\(_{11}\) field \(\mathbf e_m\) additionally contains coupled transverse and
longitudinal components and cannot be obtained from the scalar calculation
alone.

</details>

The solver finds one guided scalar spatial mode, \(m=0\), corresponding to
LP\(_{01}\). The computed eigenvalues are

\[
\boxed{
V=2.19006455,\qquad
u_0=1.58815514,\qquad
w_0=1.50802719
}.
\]

\[
\boxed{
\beta_0=5.86504106\ {\rm \mu m}^{-1},
\qquad
n_{{\rm eff},0}=1.44684793
}.
\]

Writing the reported scalar mode function as
\(\Phi_0(r)\equiv\psi_0(r)\), its centre-normalized computational solution is

\[
\boxed{
\frac{\Phi_0(r)}{\Phi_0(0)}
=
\begin{cases}
J_0(1.58815514\,r/a),&0\le r<a,\\[1mm]
\dfrac{J_0(1.58815514)}{K_0(1.50802719)}
K_0(1.50802719\,r/a),&r>a,
\end{cases}
\qquad a=4.1\,\mu{\rm m}.
}
\]

![Solved scalar LP01 envelope and transverse intensity with the waveguide boundary](assets/experiments/ch01/circular/1a_allowed_mode.png)

<details>
<summary>How to read the scalar-mode figure</summary>

- \(\psi_0(r)\) is the solved scalar LP\(_{01}\) envelope. It is not the
  complete vector field \(\mathbf e_0\).
- The left horizontal axis is radial position \(r\) in \(\mu{\rm m}\). The red
  dashed line marks the core boundary \(r=a=4.1\,\mu{\rm m}\).
- The left vertical quantity is
  \(\psi_0(r)/\psi_0(0)\). It is divided by its centre value only for plotting;
  the calculation itself uses
  \(2\pi\int_0^\infty|\psi_0|^2r\,dr=1\).
- The right panel shows
  \(|\psi_0(x,y)|^2/\max|\psi_0|^2\). This is normalized scalar intensity, so
  its colour scale is dimensionless and its maximum is one.
- The black circle in the right panel is \(r=a\). Field outside that circle is
  the evanescent cladding tail, not radiation propagating away.
- \(V=k_0a\sqrt{n_1^2-n_2^2}\) is the normalized frequency controlling scalar
  mode count and confinement.
- \(u_0=a\sqrt{n_1^2k_0^2-\beta_0^2}\) is the dimensionless transverse
  oscillation parameter inside the core.
- \(w_0=a\sqrt{\beta_0^2-n_2^2k_0^2}\) is the dimensionless cladding-decay
  parameter. Here \(w_0\) is the Latin letter \(w\), not angular frequency
  \(\omega\).
- \(n_{{\rm eff},0}=\beta_0/k_0\) is the solved effective index. It lies between
  \(n_2\) and \(n_1\).

After a polarization is chosen, the scalar approximation constructs
\(\mathbf e_{0,x}^{\rm LP}\approx\hat{\mathbf x}\psi_0\) or
\(\mathbf e_{0,y}^{\rm LP}\approx\hat{\mathbf y}\psi_0\). The figure itself
contains no polarization or longitudinal-vector information.

</details>

<details>
<summary>Parameter-sweep results and how to read them</summary>

The same eigensolve, repeated while changing one parameter at a time, gives:

![Effective-index sweeps for radius, core index, cladding index and wavelength](assets/experiments/ch01/circular/1a_mode_parameter_sweeps.png)

- Every vertical axis is the solved fundamental-mode effective index
  \(n_{{\rm eff},0}=\beta_0/k_0\).
- The four horizontal variables are core radius \(a\), core index
  \(n_{\rm core}=n_1\), cladding index \(n_{\rm clad}=n_2\), and vacuum
  wavelength \(\lambda_0\).
- One variable is changed in each panel. All other parameters retain the
  baseline values printed in the geometry figure.
- Every marker represents a new solution of the characteristic equation; the
  curves are not obtained by inserting values into a fitted formula.
- A larger \(n_{{\rm eff},0}\) means a larger propagation constant
  \(\beta_0=k_0n_{{\rm eff},0}\) at that panel's wavelength. It does not mean
  that the material index itself has changed unless the horizontal variable is
  \(n_{\rm core}\) or \(n_{\rm clad}\).

These panels track only the fundamental scalar LP\(_{01}\) branch. They do not
display higher-order or full-vector modes.

</details>

<details>
<summary>Complete Stage 2 calculation: roots, normalized modes and numerical checks</summary>

#### A. Reduce the eigenproblem to one unknown

For a trial propagation constant in the bound interval, define the
dimensionless transverse wavenumbers

\[
u^2=a^2(n_1^2k_0^2-\beta^2),
\qquad
w^2=a^2(\beta^2-n_2^2k_0^2).
\]

Adding them eliminates \(\beta\):

\[
u^2+w^2
=k_0^2a^2(n_1^2-n_2^2)
=V^2.
\]

Therefore \(w=\sqrt{V^2-u^2}\), and the interface equation derived in Stage 1
becomes the one-variable equation \(F(u)=0\) displayed in the main text.
Every acceptable root \(u_m\) defines one scalar propagation eigenvalue.

#### B. Find every physical root

Evaluate \(F(u)\) only on \(0<u<V\). Split this interval at every pole caused
by a zero of \(J_0(u)\), and search each smooth subinterval for sign changes.
Use a bracket-preserving method such as Brent's method; do not use an
unbracketed Newton iteration as the only search because it can jump across a
pole or repeatedly return the same root.

For each numerical root:

1. compute \(w_m=\sqrt{V^2-u_m^2}\);
2. compute
   \(\beta_m=\sqrt{n_1^2k_0^2-u_m^2/a^2}\);
3. reject it unless \(n_2k_0<\beta_m<n_1k_0\);
4. substitute it back into \(F\) and require a declared residual tolerance,
   for example \(|F(u_m)|<10^{-10}\).

The next weak-guidance spatial family begins at the first positive zero of
\(J_0\), \(2.40483\). Hence \(V=2.19006\) supports LP\(_{01}\) but no higher
LP spatial family. In exact vector theory HE\(_{11}\) has no cutoff and has
two orthogonal polarization states.

#### C. Construct and normalize the mode

Regularity and decay select \(J_0\) in the core and \(K_0\) in the cladding.
Continuity at \(r=a\) fixes their relative coefficient, leaving only the
overall complex constant \(A_m\). Its magnitude follows from

\[
1
=2\pi |A_m|^2
\left[
\int_0^a J_0^2(u_mr/a)\,r\,dr
+
\frac{J_0^2(u_m)}{K_0^2(w_m)}
\int_a^\infty K_0^2(w_mr/a)\,r\,dr
\right].
\]

Choose \(A_m>0\) real to fix the otherwise arbitrary global phase in the
scalar baseline. The physical relative phases produced by the source
projection are retained later in \(c_m\).

When the infinite cladding integral is evaluated on a finite grid, choose
\(r_{\max}\) so that both the omitted normalization tail and
\(|\psi_m(r_{\max})|/|\psi_m(0)|\) are below declared tolerances. Increase
\(r_{\max}\) until \(A_m\), \(\beta_m\), and later \(c_m\) stop changing at the
required precision.

#### D. Verification required before accepting a mode

For every retained root, record:

- the residual \(F(u_m)\);
- the two interface residuals for \(\psi_m\) and \(d\psi_m/dr\);
- the normalization error;
- the change in \(n_{{\rm eff},m}\) under tighter root tolerance and larger
  radial domain;
- comparison with a full-vector circular-waveguide calculation using the same
  \(a,n_1,n_2,\lambda_0\).

Then sweep \(a,n_1,n_2,\lambda_0\), repeating root enumeration rather than
assuming the number of modes remains unchanged. Save the complex mode fields,
\(\beta_m\), \(n_{{\rm eff},m}\), normalization convention, and convergence
metadata.

</details>

### Stage 3 — Define the photon and calculate its amplitudes

<details>
<summary>Photon definition and projection formulas used in Stage 3</summary>

Use the reproducible baseline \(\sigma=a=4.1\,\mu{\rm m}\) and define the
normalized centred transverse amplitude

\[
g(r;\omega)\equiv g(r)=\frac{1}{\sqrt{\pi}\sigma}
\exp\left[-\frac{r^2}{2\sigma^2}\right],
\qquad
2\pi\int_0^\infty|g(r)|^2r\,dr=1.
\]

Let the prepared one-photon spectrum satisfy

\[
\int_0^\infty|f_{\rm source}(\omega)|^2\,d\omega=1.
\]

The incident photon is

\[
|1_{\rm in}\rangle
=\int_0^\infty d\omega\,
f_{\rm source}(\omega)
\hat a_g^\dagger(\omega)|0\rangle.
\]

At each frequency, calculate the projection

\[
c_m(\omega)
=2\pi\int_0^\infty
\psi_m^*(r;\omega)g(r;\omega)\,r\,dr,
\qquad
\boxed{
f_m(\omega)=c_m(\omega)f_{\rm source}(\omega).
}
\]

The probability carried by guided channel \(m\) is

\[
P_m=\int_0^\infty|f_m(\omega)|^2\,d\omega,
\qquad
P_{\rm guided}=\sum_{m\in{\rm guided}}P_m\le1.
\]

</details>

For this centred, axisymmetric preparation, only \(\ell=0\) scalar channels
have nonzero overlap. At the central wavelength, with the mode phase chosen so
that \(\psi_0(0)>0\), the calculation returns

\[
\boxed{
c_0=0.98148796,\qquad
\arg c_0=0,\qquad
|c_0|^2=0.96331862
}.
\]

Thus, in the narrowband approximation,
\(f_0(\omega)\simeq0.98148796\,f_{\rm source}(\omega)\). The guided
LP\(_{01}\) probability is approximately \(0.96331862\); the remaining
\(0.03668138\) is radiation or unrepresented-channel content in this entrance
projection, not material absorption.

![Prepared Gaussian photon, allowed LP01 mode and probability accounting](assets/experiments/ch01/circular/1a_photon_projection.png)

<details>
<summary>How to read the photon-projection figure</summary>

- The blue curve is the solved scalar envelope \(\psi_0(r)\); the orange curve
  is the prepared transverse source amplitude \(g(r)\).
- Both curves are divided by their own value at \(r=0\) in this picture so
  their shapes can be compared. The overlap calculation uses their
  unit-integral normalizations, not the displayed peak normalization.
- \(r\), in \(\mu{\rm m}\), is radial distance, and the red dashed line is the
  waveguide boundary \(r=a\).
- \(\sigma=4.1\,\mu{\rm m}\) is the Gaussian source-width parameter in
  \(g(r)\propto e^{-r^2/(2\sigma^2)}\).
- \(c_0=2\pi\int_0^\infty\psi_0^*(r)g(r)r\,dr\) is the complex spatial overlap
  amplitude. With the present real phase convention,
  \(c_0=0.98148796\) and \(\arg c_0=0\).
- The green bar is \(|c_0|^2=0.96331862\), the probability assigned to the
  guided LP\(_{01}\) channel in this scalar entrance projection.
- The grey bar is \(1-|c_0|^2=0.03668138\). It denotes radiation or basis
  content not represented by the retained guided mode. It is not absorption.

For a narrowband photon,
\(f_0(\omega)\simeq c_0f_{\rm source}(\omega)\). This picture shows the
spatial factor \(c_0\); it does not plot the source spectrum
\(f_{\rm source}(\omega)\).

</details>

For the declared Gaussian spectrum
\(\sigma_\omega/\omega_0=10^{-3}\), the calculated group index and axial
amplitude length are

\[
\boxed{
n_g=1.45060574,
\qquad
L_A=\frac{v_g}{\sigma_\omega}=170.06010\ \mu{\rm m}
}.
\]

At \(t=0\), in the \(y=0\) plane, the normalized guided-photon amplitude
magnitude is

\[
\boxed{
\frac{|\boldsymbol\psi_{\rm guided}(x,0,z,0)|}
{\max_{x,z}|\boldsymbol\psi_{\rm guided}|}
=
\left|\frac{\Phi_0(|x|)}{\Phi_0(0)}\right|
\exp\!\left[-\left(\frac{z}{L_A}\right)^2\right]
}.
\]

![Guided-photon amplitude magnitude in an x-z slice at t=0](assets/experiments/ch01/circular/1a_spatial_amplitude.png)

<details>
<summary>How to read the spatial-amplitude figure</summary>

- The left panel is the \(x\)-\(z\) slice at \(y=0\) and \(t=0\). Here
  \(x\) is the transverse coordinate and \(z\) is the propagation coordinate.
- The two black lines at \(x=\pm a\) mark the circular core boundary in this
  slice. The field is largest near the axis and has evanescent tails outside
  the core.
- The colour is the normalized magnitude
  \(|\boldsymbol\psi_{\rm guided}|/\max|\boldsymbol\psi_{\rm guided}|\). It is
  neither the probability density \(|\boldsymbol\psi_{\rm guided}|^2\) nor an
  electric field in SI units.
- The transverse shape is the solved mode \(\Phi_0(|x|)\) from Stage 2. The
  longitudinal shape is the Fourier transform of the prepared Gaussian
  spectrum from Stage 3.
- The group index is
  \(n_g=c\,d\beta/d\omega
  =n_{\rm eff}-\lambda\,dn_{\rm eff}/d\lambda\), so the envelope velocity is
  \(v_g=c/n_g\). The finite difference used here keeps \(n_1\) and \(n_2\)
  fixed; therefore it includes waveguide dispersion but not material
  dispersion.
- \(L_A=v_g/\sigma_\omega=170.06010\,\mu{\rm m}\) is the distance at which
  the axial amplitude falls to \(e^{-1}\) of its peak. The intensity is the
  square of this envelope.
- The right panel is the on-axis cut at \(x=0\). At time \(t\), the packet
  centre moves from \(z=0\) to \(z=v_gt\).
- The rapidly varying carrier phase
  \(e^{i\beta_0z-i\omega_0t}\) disappears when the magnitude is plotted. A
  phase plot would be required to display it.

</details>

<details>
<summary>Photon-overlap sweep results and how to read them</summary>

Repeating the projection for the four one-parameter sweeps gives:

![Photon overlap sweeps for radius, core index, cladding index and wavelength](assets/experiments/ch01/circular/1a_overlap_parameter_sweeps.png)

- Every vertical axis is \(|c_0|^2\), the guided LP\(_{01}\) probability for
  the prepared transverse source at the central wavelength.
- \(|c_0|^2=1\) would mean perfect spatial matching to the retained scalar
  mode; a smaller value means more amplitude lies outside that guided channel.
- The horizontal variables \(a,n_{\rm core},n_{\rm clad},\lambda_0\) have the
  same meanings as in the effective-index sweep.
- Each marker requires two calculations: first solve and normalize the new
  \(\psi_0\), then integrate its overlap with \(g\).
- Only one waveguide parameter changes in each panel. The source width remains
  fixed at \(\sigma=4.1\,\mu{\rm m}\), including during the radius sweep.
- These values quantify entrance-mode matching. They are not the transmission
  or loss of a finite beam splitter, which requires the later scattering
  calculation.

</details>

<details>
<summary>Complete Stage 3 calculation: photon definition, projection, probabilities and reconstruction</summary>

#### A. Normalize the prepared photon

The spatial normalization constant follows directly from

\[
2\pi |C|^2
\int_0^\infty e^{-r^2/\sigma^2}r\,dr
=\pi |C|^2\sigma^2=1,
\]

so \(C=1/(\sqrt{\pi}\sigma)\), with its arbitrary global phase chosen to be
zero. For a finite-bandwidth numerical test, use

\[
f_{\rm source}(\omega)
=N_\omega
\exp\left[
-\frac{(\omega-\omega_0)^2}{4\sigma_\omega^2}
\right],
\qquad
\omega_0=\frac{2\pi c}{1.55\,\mu{\rm m}},
\qquad
\frac{\sigma_\omega}{\omega_0}=10^{-3},
\]

where

\[
N_\omega=
\left\{
\sigma_\omega\sqrt{\frac{\pi}{2}}
\left[
1+\operatorname{erf}
\left(\frac{\omega_0}{\sqrt{2}\sigma_\omega}\right)
\right]
\right\}^{-1/2}
\]

makes the integral over physical frequencies \(0<\omega<\infty\) exactly
one. This narrow spectrum is the first test, not a restriction on later
calculations.

#### B. Derive the modal coefficient

At a fixed frequency, expand the incident transverse function in the complete
scalar channel basis:

\[
g(r;\omega)
=\sum_{m\in{\rm guided}}c_m(\omega)\psi_m(r;\omega)
+
\int d\alpha\,
c_\alpha^{\rm rad}(\omega)\psi_\alpha^{\rm rad}(r;\omega).
\]

For the orthonormal guided modes

\[
2\pi\int_0^\infty
\psi_m^*(r;\omega)\psi_n(r;\omega)\,r\,dr
=\delta_{mn},
\]

taking the inner product with \(\psi_m\) gives

\[
c_m(\omega)
=2\pi\int_0^\infty
\psi_m^*(r;\omega)g(r;\omega)\,r\,dr.
\]

Thus \(c_m\) is a dimensionless spatial coupling amplitude at one frequency,
whereas \(f_{\rm source}(\omega)\) is the source's spectral amplitude.
Their product \(f_m=c_mf_{\rm source}\) is the spectral probability amplitude
for the photon to occupy guided channel \(m\). These are not several
independent source functions.

The complete post-projection state is

\[
|\Psi\rangle
=\sum_{m\in{\rm guided}}\int_0^\infty d\omega\,
f_m(\omega)\hat a_m^\dagger(\omega)|0\rangle
+
\int_0^\infty d\omega\int d\alpha\,
f_\alpha^{\rm rad}(\omega)
\hat a_\alpha^\dagger(\omega)|0\rangle.
\]

For a lossless entrance projection into a complete guided-plus-radiation
basis,

\[
\sum_m|c_m(\omega)|^2
+\int d\alpha\,|c_\alpha^{\rm rad}(\omega)|^2=1.
\]

Keeping only guided modes makes their summed probability less than or equal
to one; the missing part must be labelled radiation or unrepresented-channel
content, not absorption. Absorption requires a lossy material or an explicit
environmental channel.

#### C. Preserve symmetry and complex phase

The angular integral between the centred source and
\(e^{i\ell\phi}\) vanishes for every \(\ell\ne0\). A lateral displacement
breaks this selection rule and requires a two-dimensional overlap integral.
Even when the first centred calculation makes \(c_0\) real under the chosen
phase convention, later calculations must retain complex values because
relative phase determines interference in the two-waveguide beam splitter.

#### D. Reconstruct the photon amplitude

Within the guided subspace, reconstruct

\[
\boldsymbol\psi_{\rm guided}(\mathbf r,t)
=\sum_m\int_0^\infty d\omega\,
\mathcal E_m(\omega)f_m(\omega)
\mathbf e_m(x,y;\omega)
e^{i\beta_m(\omega)z-i\omega t}.
\]

The factor \(\mathcal E_m\) is fixed by the declared electromagnetic
single-photon normalization. The scalar baseline may first plot the
dimensionless envelope obtained by setting \(\mathcal E_m=1\), but it must
label that plot as an envelope rather than an SI electric field.

For the one retained mode and a narrow spectrum, take
\(\mathbf e_0(x,y;\omega)\simeq\mathbf e_0(x,y;\omega_0)\),
\(c_0(\omega)\simeq c_0(\omega_0)\), and linearize the propagation constant:

\[
\beta_0(\omega)
\simeq
\beta_0(\omega_0)
+\frac{\omega-\omega_0}{v_g},
\qquad
v_g:=\left(\frac{d\beta_0}{d\omega}\right)^{-1}
=\frac{c}{n_g}.
\]

The Fourier transform of the Gaussian spectral amplitude declared in part A
then gives, up to the frequency-independent normalization and phase,

\[
\boldsymbol\psi_{\rm guided}(\mathbf r,t)
\propto
\mathbf e_0(x,y;\omega_0)
e^{i\beta_0z-i\omega_0t}
\exp\!\left[-\sigma_\omega^2
\left(t-\frac{z}{v_g}\right)^2\right].
\]

Consequently, at \(t=0\), the axial amplitude envelope is
\(e^{-(z/L_A)^2}\), where

\[
L_A:=\frac{v_g}{\sigma_\omega}
=\frac{\lambda_0}{2\pi n_g(\sigma_\omega/\omega_0)}.
\]

The plotted scalar result replaces the vector field by the solved transverse
envelope \(\Phi_0(r)\), displays only the normalized magnitude, and therefore
does not require choosing the absolute single-photon factor
\(\mathcal E_0\). Material indices are held fixed when evaluating \(n_g\), so
this baseline includes waveguide dispersion only.

#### E. Numerical implementation and validation

1. Solve and normalize \(\psi_m(r;\omega_j)\) at every spectral grid point.
2. Evaluate the complex overlap by converged quadrature on the same radial
   domain.
3. Form \(f_m(\omega_j)=c_m(\omega_j)f_{\rm source}(\omega_j)\).
4. Integrate \(|f_m|^2\) over frequency and verify probability accounting.
5. Reconstruct the time-dependent envelope with enough frequency samples to
   avoid time-window aliasing.
6. Repeat for several radial domains, quadrature tolerances and frequency-grid
   spacings.
7. Sweep \(\sigma\), introduce a lateral offset on a two-dimensional grid, and
   retain both \(|c_m|\) and \(\arg c_m\).
8. Replace the scalar overlap by the full-vector solver's declared
   power/reciprocity overlap for HE\(_{11}\), including both
   \(\mathbf E\) and \(\mathbf H\).

The accepted output is the data set
\(\{c_m(\omega_j),f_m(\omega_j),P_m\}\), accompanied by spatial, spectral and
quadrature convergence records.

</details>

### Stage 4 — Reproduce the generated pictures

The figures embedded in Stages 1–3 and their numerical values are generated by
[generate_1a_figures.py](experiments/ch01_single_waveguide/circular/generate_1a_figures.py).
From the directory containing this note, run

    python experiments/ch01_single_waveguide/circular/generate_1a_figures.py

The machine-readable output is
[1a_results.json](assets/experiments/ch01/circular/1a_results.json). The
end-to-end regression test is
[test_generate_1a_figures.py](experiments/ch01_single_waveguide/circular/test_generate_1a_figures.py).
These generated plots are implemented scalar LP\(_{01}\) regression evidence;
they remain pending independent convergence qualification and do not pretend
to be a full-vector HE\(_{11}\) component validation.

### Stage 5 — Study parameters and determine function

**Implemented scalar regression baseline (pending convergence qualification):** a = 4.1 um, n1 = 1.450, n2 = 1.444, lambda0 = 1.55 um,
source sigma = 4.1 um, sigma_omega/omega0 = 1e-3,
scalar material loss = 0, indices held fixed in the present dispersion calculation.

Device parameters change the waveguide itself and therefore require a new
Maxwell-mode solution. Photon/source parameters change the prepared state; at
one accepted frequency they normally reuse the accepted modes and repeat only
the projection. Numerical parameters test convergence rather than define a
different physical device.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Core radius \(a\) | Device | 4.1 \(\mu\mathrm{m}\); **implemented** sweep 2.7--6.0 \(\mu\mathrm{m}\) | Sets normalized frequency, cutoff, area, and confinement | Rebuild \(n(r)\); solve and normalize all modes, then re-project the source | \(V\), mode count, \(\beta_m\), \(n_{\mathrm{eff},m}\), profiles, area, confinement, \(c_m\), \(f_m\) |
| Core index \(n_1\) | Device | 1.450; **implemented** sweep 1.446--1.456 | Sets index contrast and core guidance | Rebuild \(n(r)\); solve/normalize all modes, then re-project | \(V\), mode count, \(\beta_m\), \(n_{\mathrm{eff},m}\), profiles, area, confinement, \(c_m\), \(f_m\) |
| Cladding index \(n_2\) | Device | 1.444; **implemented** sweep 1.438--1.448 | Sets index contrast and evanescent confinement | Rebuild \(n(r)\); solve/normalize all modes, then re-project | \(V\), mode count, \(\beta_m\), \(n_{\mathrm{eff},m}\), profiles, area, confinement, \(c_m\), \(f_m\) |
| Vacuum wavelength \(\lambda_0\) | Device-response grid and source central frequency | 1.55 \(\mu\mathrm{m}\); **implemented** sweep 1.25--1.85 \(\mu\mathrm{m}\) | Changes \(V\), the device response, and source centre frequency | Modes and scattering must be recalculated at each frequency; re-project the source | \(V\), mode count, \(\beta_m\), \(n_{\mathrm{eff},m}\), \(n_{g,m}\), profiles, \(c_m\), \(f_m\), photon amplitude |
| Material dispersion \(n_i(\omega)\) | Device | Present scalar baseline holds indices fixed; dispersive study **planned** | Adds material to group response | Recalculate dispersive modes and derivatives at each frequency, then re-project | \(\beta_m\), \(n_{\mathrm{eff},m}\), \(n_{g,m}\), \(f_m\), space-time photon amplitude |
| Absorption \(\operatorname{Im}\epsilon\) | Device | Zero; lossy study **planned** | Introduces material absorption, distinct from radiation residual | Recalculate lossy modes with the common Stage 2 left/right reciprocity rule or solve the driven scattering problem, then close the absorption ledger | Complex \(\beta_m\), adjoint/normalization data, reconstructed-field power, attenuation, radiation residual, absorption, photon amplitude |
| Source radial width \(\sigma\) | Photon/source | 4.1 \(\mu\mathrm{m}\); controlled sweep **planned** | Matches or mismatches the transverse mode | Reuse accepted modes at fixed frequency; repeat complex projection | Complex \(c_m\), \(f_m\), guided probability, radiation residual, photon amplitude |
| Spectral bandwidth \(\sigma_\omega/\omega_0\) | Photon/source | \(10^{-3}\); sweep **planned** | Sets temporal/longitudinal photon extent | Reuse accepted modes on the frequency grid; repeat spectral projection and reconstruction | Complex \(f_m\), guided probability, radiation residual, space-time photon amplitude |
| Source offset \((x_0,y_0)\) | Photon/source | Zero; two-dimensional sweep **planned** | Tests alignment and symmetry selection | Reuse accepted modes; repeat two-dimensional complex projection | Complex \(c_m\), \(f_m\), modal probabilities, radiation residual, photon amplitude |
| Polarization | Photon/source plus full-vector channel selection | Scalar baseline omits it; full-vector HE\(_{11}\) study **planned** | Selects the two HE\(_{11}\) polarization channels | Recalculate with the full-vector solver; project each selected channel | Vector profiles, complex \(c_m\), \(f_m\), guided probability, photon amplitude |
| Radial domain/grid and root/quadrature tolerances | Numerical | Present grid: 900 core plus 2100 cladding samples; outer radius follows the generator formula; bisection tolerance \(10^{-13}\); convergence study required | Controls radial, root, and overlap accuracy | Recalculate numerical solution and compare convergence; physical inputs remain fixed | Roots, \(\beta_m\), normalized profiles, area, confinement, complex \(c_m\), probability residuals |
| Spectral samples and full-vector mesh/PML | Numerical | Planned convergence controls | Controls time reconstruction, vector discretization, and open-boundary accuracy | Recalculate convergence sequence with physical inputs fixed | \(n_{g,m}\), complex \(f_m\), photon amplitude, mode leakage/radiation residual, tolerance records |

**Controlled cases:** single-mode; near first cutoff; multimode; weak and
strong confinement; matched and mismatched source; both HE\(_{11}\)
polarizations; and lossless and lossy material.

**Required outputs:** \(V\); complete guided-mode count; \(\beta_m\);
\(n_{\mathrm{eff},m}\); \(n_{g,m}\); mode profiles; effective area;
confinement; complex \(c_m\); \(f_m\); guided probability; radiation residual;
and the space-time photon amplitude. Radiation residual is power not accounted
for by the guided channels in the declared lossless/open-boundary calculation;
it is not material absorption. A lossy calculation must report absorption
separately.

**Implementation status:** **implemented** results are the scalar LP\(_{01}\)
baseline; radius, core-index, cladding-index, and wavelength sweeps for
effective index and overlap; centered Gaussian projection; and the normalized
spatial-amplitude plot. They are implemented regression evidence, not a fully
converged or full-vector validation. Independent domain, grid, quadrature,
root/derivative, and sweep-data convergence remain required before this
baseline may be called verified. **Planned** calculations are root enumeration
beyond LP\(_{01}\), exact full-vector HE\(_{11}\) polarizations, lateral
offset, loss/material dispersion, multimode photon projections, and every
listed tolerance study not already generated.

<details>
<summary>Complete Experiment 1A parameter-study procedure</summary>

1. Reproduce the implemented scalar regression baseline, then independently
   converge the domain, grid, quadrature, root and derivative evaluations, and
   every exported sweep data set before interpreting it as verified evidence.
2. Change one parameter at a time while all other device, photon/source, and
   numerical controls remain fixed.
3. After any device change, rebuild \(n(r)\), calculate \(V\), enumerate every
   guided root, solve and normalize the modes, and calculate \(\beta_m\),
   effective and group indices, effective area, and confinement.
4. For a source-only change at the same frequency, reuse accepted modes and
   repeat only the source projection.
5. Perform selected radius--wavelength and contrast--wavelength maps.
6. Detect cutoff and guided-mode-count changes from root enumeration; never
   assume that the device remains single-mode.
7. Retain complex coefficients \(c_m\) and \(f_m\), including phase, and use
   them to reconstruct the space-time photon amplitude.
8. Close guided, radiation, and absorption accounting according to the solver
   used: retain radiation residual separately from material absorption.
9. Repeat numerical convergence checks and export parameter-tagged data and
   figures.

</details>

## 1.3 Experiment 1B — symmetric slab validation

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted production record fixes the lossless baseline at half-width
`0.25 um`, core index `2.0`, cladding index `1.44`, and vacuum wavelength
`1.55 um`. The centred TE Gaussian has width `0.4 um`. The transverse
numerical window is `[-4,4] um` with `0.0025 um` spacing, quadrature order 8,
root tolerance `1e-12`, and nine spectral samples. Fields are real at the
declared zero-phase reference; TE `E_y` and TM `H_y` retain their separate
unit-L2 scalar sign/normalization conventions.

The slab is the algebraic and code-validation case because its TE and TM
characteristic equations are simpler than the exact circular vector problem:

\[
n(x)=
\begin{cases}
n_1,&|x|<a,\\
n_2,&|x|>a.
\end{cases}
\]

Use

\[
\lambda_0=1.55\ \mu{\rm m},\qquad
n_1=2.00,\qquad
n_2=1.44,\qquad
a=0.25\ \mu{\rm m}.
\]

For either scalar family, the regional equation is

\[
\frac{d^2\psi}{dx^2}
+[n^2(x)k_0^2-\beta^2]\psi=0.
\]

For TE polarization take \(\psi_{\rm TE}=E_y\). With constant permeability,
require continuity of \(E_y\) and \(dE_y/dx\) at \(x=\pm a\). For TM
polarization take \(\psi_{\rm TM}=H_y\), and require continuity of \(H_y\)
and \(\epsilon^{-1}dH_y/dx\). Both families decay as \(|x|\to\infty\) and
obey \(n_2k_0<\beta<n_1k_0\).

For scalar code regression only, impose separate unit-\(L^2\) conventions
\(\int|E_y|^2dx=1\) and \(\int|H_y|^2dx=1\). These are numerical
normalizations, not a common electromagnetic power normalization. Final
coupling or power comparisons must reconstruct the complementary electric and
magnetic components and use the same full-vector power/reciprocity
normalization for TE and TM.

<details>
<summary>Why the slab is retained after the circular example</summary>

The slab is the simplest exact root-finding and overlap unit test. It isolates
the numerical algorithm from two-dimensional meshing and provides fixed values
that later solvers must reproduce.

</details>

### Stage 2 — Solve and calculate the allowed modes

The accepted analytic solve contains TE0 and TM0. TE0 has
`beta=7.2882805177500325 rad/um`, `n_eff=1.7979471001124276`,
`u=0.8877591934710543`, and `w=1.0910194114505452`; TM0 has
`beta=6.9420980078773225 rad/um` and `n_eff=1.7125472807422166`. The
independent scalar-FEM TE check differs from the analytic value by
`1.7436510122426085e-06`, with maximum eigenpair residual
`1.3136292933658674e-12`. All 23 stored target, interface, normalization,
parity, decay, convergence, power, tracking, and closure decisions pass.

With

\[
u=ha,\quad w=qa,\quad
h^2=n_1^2k_0^2-\beta^2,\quad
q^2=\beta^2-n_2^2k_0^2,
\]

the TE even and odd equations are

\[
u\tan u=w,\qquad -u\cot u=w.
\]

For a nonmagnetic slab, the TM even and odd equations are

\[
u\tan u=\frac{n_1^2}{n_2^2}w,
\qquad
-u\cot u=\frac{n_1^2}{n_2^2}w.
\]

The existing recorded numerical targets are TE targets. For that TE branch,
the declared parameter set has one guided mode and the expected values are

\[
V=1.406570,\quad
u_0=0.887759,\quad
w_0=1.091019,\quad
n_{{\rm eff},0}=1.797947.
\]

The solver must enumerate all parity intervals, solve every TE and TM
characteristic equation with bracketed roots, normalize every accepted scalar
mode under its declared convention, and verify the polarization-specific
interface and decay conditions.

### Stage 3 — Define the photon and calculate its amplitudes

For the accepted centred TE input, the TE0 coefficient is
`0.9719981326938862+0j` and its probability is `0.9447803699604017`.
The complete ledger is guided `0.9447803699604017`,
radiation-or-unrepresented `0.05521963003959829`, material absorption zero,
reflection not modelled, and probability-closure error zero. The remainder is
unrepresented source probability, not measured propagation loss.

For the unit-\(L^2\)-normalized TE electric-field Gaussian test amplitude

\[
g(x)\propto\exp[-x^2/(2\sigma^2)],
\qquad \sigma=0.40\ \mu{\rm m},
\]

the recorded TE scalar overlap target is

\[
c_0\approx0.971998,\qquad |c_0|^2\approx0.944780.
\]

Calculate

\[
c_m^{\rm TE}=\int_{-\infty}^{\infty}E_{y,m}^*(x)g(x)\,dx,
\qquad
f_m(\omega)=c_m(\omega)f_{\rm source}(\omega).
\]

A scalar TM regression may analogously use a separately unit-\(L^2\)-normalized
\(H_y\) test field, but that coefficient is only a numerical convention. A TM
photon projection must reconstruct the electric and magnetic fields and use
the common full-vector power/reciprocity overlap; it must not reuse the TE
\(E_y\) overlap formula blindly. The implementation must reproduce the
recorded TE values before its structure is reused for two-dimensional
geometries.

### Stage 4 — Generate the required pictures

Accepted, clickable production artifacts are the
[geometry](assets/experiments/ch01/slab/1b_geometry.png),
[allowed modes](assets/experiments/ch01/slab/1b_allowed_modes.png),
[photon projection](assets/experiments/ch01/slab/1b_photon_projection.png),
[spatial amplitude](assets/experiments/ch01/slab/1b_spatial_amplitude.png),
[parameter sweeps](assets/experiments/ch01/slab/1b_parameter_sweeps.png),
[convergence](assets/experiments/ch01/slab/1b_convergence.png),
[accepted JSON](assets/experiments/ch01/slab/1b_results.json), and
[field arrays](assets/experiments/ch01/slab/1b_fields.npz).

Reproduce from `experiments/ch01_single_waveguide/slab` with
`python run_1b.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/slab --profile production`.

Generate the index profile with \(x=\pm a\) marked, every signed TE and TM mode,
source-versus-mode overlay, \(|c_m|^2\), \(\arg c_m\) when nonzero phases are
introduced, the evanescent tail, and root/mesh convergence.

### Stage 5 — Study parameters and determine function

The production run executed half-width `[0.2,0.25,0.3] um`, core-index
`[1.9,2.0,2.1]`, cladding-index `[1.42,1.44,1.46]`, wavelength
`[1.5,1.55,1.6] um`, source-width `[0.3,0.4,0.5] um`, and source-offset
`[-0.25,0,0.25] um` sweeps. Root-tolerance, grid, domain, quadrature, and
spectral-sampling studies also ran. The accepted centre point reproduces all
frozen analytic targets and passes every predeclared gate.

**Still planned / non-goals:** no PML leakage, no material loss, no interface reflection, and no 2B scattering is inferred from this uniform, lossless slab eigenmode/projection result.

**Declared analytic baseline:** \(a=0.25\ \mu\mathrm{m}\), \(n_1=2.00\),
\(n_2=1.44\), \(\lambda_0=1.55\ \mu\mathrm{m}\), and a TE Gaussian source
with \(\sigma=0.40\ \mu\mathrm{m}\).

Device and frequency changes alter the slab eigenproblem: enumerate every
even and odd TE and TM root interval again before accepting and normalizing
the modes. At accepted frequencies, source-only changes reuse those normalized
modes and repeat the complex projections. Numerical changes repeat the same
physical case to establish convergence.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Half-width \(a\) | Device | 0.25 \(\mu\mathrm{m}\); `[0.2,0.25,0.3] um` production sweep **executed** | Sets normalized frequency, cutoff, and transverse confinement | Rebuild the slab; enumerate all even/odd TE/TM root intervals, solve and normalize every accepted mode, then re-project | \(V\), complete mode count, parity, cutoff, \(\beta_m\), \(n_{\mathrm{eff},m}\), profiles, complex \(c_m\), \(f_m\) |
| Core index \(n_1\) | Device | 2.00; `[1.9,2.0,2.1]` production sweep **executed** | Sets core phase accumulation and index contrast | Rebuild the slab and enumerate all even/odd TE/TM root intervals again; solve, normalize, and re-project | \(V\), roots, mode count, cutoff, \(\beta_m\), effective/group indices, profiles, amplitudes |
| Cladding index \(n_2\) | Device | 1.44; `[1.42,1.44,1.46]` production sweep **executed** | Sets decay, cutoff, and confinement | Rebuild the slab and enumerate all even/odd TE/TM root intervals again; solve, normalize, and re-project | \(V\), roots, mode count, cutoff, decay constants, \(\beta_m\), indices, amplitudes |
| Vacuum wavelength \(\lambda_0\) | Device-response grid and source central frequency | 1.55 \(\mu\mathrm{m}\); `[1.5,1.55,1.6] um` production sweep **executed** | Changes normalized frequency, allowed modes, and propagation | At every frequency enumerate all even/odd TE/TM root intervals again, solve and normalize, then re-project | \(V\), mode count, cutoff, \(\beta_m\), \(n_{\mathrm{eff},m}\), \(n_{g,m}\), profiles, complex amplitudes |
| Material dispersion \(n_i(\omega)\) | Device | Indices fixed at the analytic target; dispersive model **planned** | Adds material contribution to spectral and group response | At each frequency update both indices, enumerate all even/odd TE/TM intervals again, solve/normalize, and re-project | Dispersive \(\beta_m\), effective/group indices, cutoff, complex \(f_m\), space-time amplitude |
| Absorption \(\operatorname{Im}\epsilon\) | Device | Zero in the analytic target; lossy study **planned** | Produces attenuation distinct from nonguided radiation | Enumerate every TE/TM parity branch from the lossless intervals; apply the common Stage 2 left/right reciprocity normalization to each complex continuation, then re-project | Complex \(\beta_m\), left/right modes, \(N_m\), attenuation, reconstructed-field power, radiation residual, absorption, amplitudes |
| TE/TM source polarization | Photon/source | TE analytic target; TE and TM cases **planned** | Selects the compatible modal family | Reuse accepted normalized modes at fixed frequencies; repeat polarization-resolved complex projections | Complex \(c_m\), \(f_m\), TE/TM guided probabilities, radiation residual |
| Source width \(\sigma\) | Photon/source | 0.40 \(\mu\mathrm{m}\); `[0.3,0.4,0.5] um` production sweep **executed** | Controls transverse mode matching | Reuse accepted normalized modes; repeat complex projection | Complex \(c_m\), \(f_m\), guided probabilities, radiation residual, reconstructed amplitude |
| Lateral displacement \(x_0\) | Photon/source | Zero; `[-0.25,0,0.25] um` production sweep **executed** | Breaks centred-source parity selection and populates additional modes | Reuse accepted normalized modes; repeat complex projection | Parity-resolved complex amplitudes, probabilities, radiation residual |
| Transverse phase/parity | Photon/source | Real even Gaussian target; even, odd, and phase-shaped sources **planned** | Enforces or breaks even/odd selection rules and changes modal phase | Reuse accepted normalized modes; repeat phase-sensitive complex projection | Complex \(c_m\), \(f_m\), selected/suppressed modes, phase, reconstructed amplitude |
| Spectral bandwidth | Photon/source | Monochromatic overlap target; finite bandwidth **planned** | Sets longitudinal and temporal photon extent | Reuse accepted normalized modes on the accepted frequency grid; repeat spectral projection and reconstruction | Complex \(f_m(\omega)\), modal probabilities, radiation residual, space-time amplitude |
| Root intervals and tolerance | Numerical | Every TE/TM parity interval; `[1e-8,1e-12]` tolerance check **executed** | Controls complete and accurate root enumeration | Repeat all interval scans and bracketed solves with physical/source inputs fixed | Root count, roots, cutoff decisions, \(\beta_m\), tolerance history |
| Transverse domain, grid, and quadrature | Numerical | Domain `[3.2,4,5] um`, grid `[0.01,0.005,0.0025] um`, and quadrature `[4,8]` studies **executed** | Controls tail truncation, normalization, and overlap accuracy | Repeat normalization and complex projection, and compare converged modal quantities | Normalization error, interface/decay residuals, \(\beta_m\), complex \(c_m\), probability residual |
| Spectral sampling | Numerical | `[5,9]` sample comparison **executed** | Controls group-index derivatives and time-window reconstruction | Repeat the same spectral calculation with refined sampling | \(n_{g,m}\), complex \(f_m\), probability closure, reconstructed amplitude convergence |

**Controlled cases:** single-mode; multimode; near cutoff; even- and odd-source
selection; TE and TM; matched and mismatched source; and lossless and lossy
material.

**Required outputs:** normalized frequency; complete TE/TM guided-mode count;
parity; cutoff; \(\beta_m\); effective and group indices; normalized signed
profiles; complex \(c_m\) and \(f_m\); guided probabilities; radiation
residual; and reconstructed space-time amplitude. Material absorption must be
reported separately. A pure uniform-guide eigenmode/projection calculation
does not determine reflection; if a launch interface is added, its backward
or reflected probability must be a separate ledger rather than folded into
radiation or absorption. The scalar TE and TM unit-\(L^2\) conventions are
reported separately; any electromagnetic TE/TM power comparison uses
reconstructed complementary fields and one common full-vector normalization.

**Implementation status:** **implemented**. The accepted production solver,
figures, stored arrays, analytic targets, convergence studies, and six
parameter/source sweeps are linked above. Broader lossy, launch-interface,
multimode, and finite-device cases remain outside this accepted baseline.

<details>
<summary>Complete Experiment 1B parameter-study procedure</summary>

1. Encode and validate the declared analytic baseline without treating the
   recorded targets as newly computed results.
2. Partition \(0<u<V\) at every tangent or cotangent singularity and cutoff,
   bracket every continuous even and odd interval separately for TE and TM,
   reject poles and duplicate roots, and verify the physical bounds on
   \(\beta\).
3. Normalize every accepted signed TE \(E_y\) and TM \(H_y\) scalar mode
   separately on a converged transverse domain and verify its correct
   interface continuity, parity, evanescent decay, and orthogonality.
4. Reconstruct complementary electric and magnetic fields before any common
   TE/TM coupling or power comparison. Apply source symmetry selection rules
   explicitly: an exactly even source
   has zero overlap with normalized odd modes, while displacement or an odd or
   phase-shaped source requires the full complex projection.
5. Sweep one device or source parameter at a time. After any device or
   frequency change, enumerate all TE/TM parity intervals again; for a
   source-only change, reuse only modes accepted at those frequencies.
6. Produce selected width--wavelength and contrast--wavelength maps, track
   every cutoff and mode-count change from the root enumeration, and retain
   complex \(c_m\) and \(f_m\) when reconstructing the photon.
7. Close the probability ledger with guided probability and a radiation
   residual. Keep material absorption and, when a launch model exists,
   reflection as distinct channels.
8. Converge root tolerance, transverse domain, grid/quadrature, and spectral
   sampling; export parameter-tagged roots, modes, projections, ledgers, and
   required figures.

</details>

## 1.4 Experiment 1C — rectangular dielectric waveguide

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless baseline is a `0.66 um` by `0.3 um` rectangular core
with core index `2.0`, cladding index `1.44`, and vacuum wavelength `1.55 um`.
The full-vector FEM domain is `[-2,2] x [-2,2] um`; accepted mesh scale is
`0.75`, element order is 1, and six candidate modes are requested. The source
is a centred unit-forward-power Gaussian with waists `(0.45,0.3) um`, Jones
vector `(1+0j,0+0j)`, and the stored phase-reference convention. Dielectric
interfaces are resolved by the conforming Gmsh mesh; the finite-domain
boundary is the declared truncation for this lossless baseline.

Use a full two-dimensional cross-section with at least

\[
\mathbf p=(w,h,n_{\rm core},n_{\rm upper},n_{\rm lower},\lambda_0).
\]

If upper and lower claddings differ, do not impose vertical symmetry. Later
models may add sidewall angle, corner rounding, etch depth, and material
dispersion.

Solve the full-vector uniform-guide Maxwell equation from the common protocol.
Use exact dielectric interface conditions, an outer PML or sufficiently distant
decaying boundary, and a documented power normalization. State every symmetry
condition; none may be inferred only from the drawing.

<details>
<summary>Why the rectangular guide requires the vector equation</summary>

The structure varies in both transverse directions. Its quasi-TE and quasi-TM
fields generally contain longitudinal components and cannot be represented
exactly by the one-component slab equation.

</details>

### Stage 2 — Solve and calculate the allowed modes

The accepted 6,672-triangle solve retained two bound modes. The principal
quasi-TE mode has `beta=6.133036371431807+0j rad/um`,
`n_eff=1.5129597347474177+0j`, TE fraction `0.9919128126615334`, effective
area `1.1341841185790327 um^2`, and core confinement
`0.44963601625357397`; its power error is zero and algebraic residual is
`8.007260468247265e-14`. The second retained mode is quasi-TM with
`n_eff=1.4744575845746204+0j`. Mesh-, domain-, and order-check drifts are
`4.37914619384472e-05`, `2.35886568482613e-05`, and
`8.31261564362418e-05`. All seven stored convergence, power, residual,
tracking, and ledger gates pass.

Use a full-vector FDE or FEM eigensolver. A scalar slab calculation may provide
an effective-index estimate but is not the final rectangular-guide result.
For the declared baseline, request enough candidate eigenpairs to enumerate
the complete retained mode set. Classify every mode as quasi-TE/quasi-TM and
bound/leaky under the frozen rules, normalize it with the declared vector
inner product, and export every complex electric and magnetic component,
\(\beta_m\), and the eigenpair residual. Establish stability of the mode
inventory, eigenvalues, fields, and normalization under mesh, domain, PML,
search-window, and requested-mode-count refinement.

### Stage 3 — Define the photon and calculate its amplitudes

The accepted complex coefficients are `0.9649105305820311+0j` for the
principal quasi-TE mode and `1.5402094977435963e-05+0j` for the retained
quasi-TM mode, with probabilities `0.9310523320280968` and
`2.372245296939581e-10`. The full retained-basis ledger is source power
`1.0000000000000004 W`, guided probability `0.9310523322653209`,
radiation-or-unrepresented probability `0.06894766773467909`, and closure
error is zero. The latter is missing basis representation, not propagation
loss.

Define a complex two-dimensional source field and spectrum at the reference
plane. Sweep source waist, horizontal and vertical offset, polarization and
wavelength. Use full-vector power overlap to calculate \(c_m(\omega)\) and
\(f_m(\omega)\), and reconstruct a finite-bandwidth wavepacket for at least one
single-mode parameter set.

### Stage 4 — Generate the required pictures

Accepted, clickable production artifacts are the
[geometry](assets/experiments/ch01/rectangular/1c_geometry.png),
[mode components](assets/experiments/ch01/rectangular/1c_mode_components.png),
[intensity and Poynting flux](assets/experiments/ch01/rectangular/1c_intensity_poynting.png),
[photon projection](assets/experiments/ch01/rectangular/1c_photon_projection.png),
[parameter sweeps](assets/experiments/ch01/rectangular/1c_parameter_sweeps.png),
[convergence](assets/experiments/ch01/rectangular/1c_convergence.png),
[accepted JSON](assets/experiments/ch01/rectangular/1c_results.json),
[field arrays](assets/experiments/ch01/rectangular/1c_fields.npz), and the
[Gmsh mesh](assets/experiments/ch01/rectangular/1c_mesh.msh).

Reproduce from `experiments/ch01_single_waveguide/rectangular` with
`python run_1c.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/rectangular --profile production`.

- geometry-overlaid \(E_x,E_y,E_z\) magnitude and phase-sensitive plots;
- relevant \(H_x,H_y,H_z\) components;
- \(|\mathbf E|^2\) and longitudinal Poynting-flux maps;
- \(n_{\rm eff}\), group index when dispersion is included, effective area,
  and core-confinement factor;
- guided mode count and cutoff versus width and height;
- complex photon amplitudes versus source offset and polarization.

### Stage 5 — Study parameters and determine function

Production executed width `[0.6,0.66,0.72] um`, height `[0.25,0.3,0.35] um`,
wavelength `[1.5,1.55,1.6] um`, horizontal source offset
`[-0.25,0,0.25] um`, and source polarization `[x,45-deg,y]` sweeps. Mesh,
domain, and element-order studies also ran. The accepted centre case is a
power-normalized, strongly quasi-TE bound mode and passes every predeclared
gate.

**Still planned / non-goals:** no PML leakage, no material loss, no interface reflection, and no 2B scattering is inferred from this nondispersive, lossless, uniform-cross-section FEM result.

**Accepted numerical baseline:** the versioned parameter file freezes width
\(w\), height \(h\), corner radius, sidewall angle,
\(n_{\rm core}(\omega)\), upper, lower, and substrate indices, wavelength
grid, material loss and anisotropy, the complete complex source definition,
domain, mesh, PML, eigenvalue search window, requested mode count, eigensolver
tolerances, and the bound/leaky classification rule. Values and sweep ranges
for the accepted claim come only from that file and its accepted JSON.

Device and wavelength changes require the full-vector operator to be rebuilt
and the complete guided-mode set to be enumerated, normalized, and classified
again. Source-only changes at accepted frequencies reuse the accepted modes
and repeat the complex full-vector overlap. Numerical changes repeat an
unchanged physical/source case as convergence tests.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Width \(w\) | Device | `0.66 um`; `[0.6,0.66,0.72] um` production sweep **executed** | Sets horizontal confinement, cutoff, and polarization splitting | Rebuild cross-section; enumerate/classify and normalize all vector modes, then re-project | Guided-mode count, cutoff, complex fields, \(\beta_m\), indices, polarization fractions, area, confinement, overlaps |
| Height \(h\) | Device | `0.3 um`; `[0.25,0.3,0.35] um` production sweep **executed** | Sets vertical confinement and aspect ratio | Rebuild; enumerate/classify and normalize all modes, then re-project | Mode count, cutoff, complex fields, \(\beta_m\), indices, polarization fractions, area, confinement, overlaps |
| Aspect ratio \(w/h\) | Device-derived geometry | Derived from frozen \(w,h\); controlled sweep/map **planned** | Organizes quasi-TE/quasi-TM splitting and modal shape | Rebuild each declared \(w,h\) pair; enumerate/classify all modes and re-project | Splitting, mode count, polarization fractions, effective/group indices, field and overlap maps |
| Corner radius and sidewall angle | Device | Frozen-file values; sharp/rounded and angle studies **planned** | Changes interfaces, local fields, and fabrication sensitivity | Remesh exact boundary with local refinement; solve/classify all modes and re-project | Complex fields, corner convergence, \(\beta_m\), area, confinement, complex amplitudes |
| Core index \(n_{\rm core}\) | Device | Frozen \(n_{\rm core}(\omega)\); contrast sweep **planned** | Sets core guidance and material contribution | Rebuild material model at every frequency; enumerate/classify all modes and re-project | Mode count, \(\beta_m\), effective/group indices, confinement, Poynting flux, amplitudes |
| Upper, lower, and substrate indices | Device | Frozen-file values; symmetric/asymmetric study **planned** | Set leakage paths, vertical asymmetry, and polarization mixing | Rebuild all regions without imposing invalid symmetry; enumerate/classify all modes and re-project | Complex fields, mode count, indices, polarization fractions, confinement, leakage/radiation diagnostics |
| Vacuum wavelength \(\lambda_0\) | Device-response grid and source central frequency | `1.55 um`; `[1.5,1.55,1.6] um` production sweep **executed** | Changes normalized dimensions, dispersion, cutoff, and source centre | At every wavelength rebuild materials/operator; enumerate/classify and normalize all modes, then re-project | Mode count, cutoff, \(\beta_m\), effective/group indices, fields, complex amplitudes, wavepacket |
| Material dispersion | Device | Frozen material functions; comparison with nondispersive control **planned** | Adds material contribution to spectral/group response | Recalculate material tensors and all modes at each wavelength, then re-project | Dispersive \(\beta_m\), effective/group indices, complex \(f_m\), space-time amplitude |
| Anisotropy | Device | Frozen tensor model; isotropic/anisotropic control **planned** | Couples field components and changes polarization classification | Rebuild tensor permittivity; solve and classify full-vector modes, then re-project | All complex field components, splitting, polarization fractions, flux, complex amplitudes |
| Absorption | Device | Frozen loss model; lossless/lossy control **planned** | Produces material attenuation distinct from open-boundary leakage | Solve the non-Hermitian problem with the common Stage 2 left/right reciprocity product, export its adjoint data, and repeat projections | Complex \(\beta_m\), left/right modes, \(N_m\), reconstructed-field power, leakage/radiation, absorption, amplitudes |
| Two-dimensional source waists | Photon/source | Frozen \((\sigma_x,\sigma_y)\); matched/mismatched sweep **planned** | Control transverse matching to vector modes | Reuse accepted modes at fixed frequencies; repeat complex full-vector overlap | Complex overlaps and photon amplitudes, modal probabilities, radiation residual, wavepacket |
| Source \(x/y\) offset | Photon/source | Centred; horizontal `[-0.25,0,0.25] um` production sweep **executed**; vertical sweep planned | Breaks transverse symmetries and redistributes modal population | Reuse accepted modes; repeat complex full-vector overlap | Mode-resolved complex amplitudes and phases, probabilities, radiation residual |
| Polarization/Jones vector | Photon/source | `(1+0j,0+0j)` baseline; `[x,45-deg,y]` production sweep **executed** | Selects vector channels and tests polarization splitting | Reuse accepted modes; repeat power/reciprocity overlap for every component | Complex overlaps, polarization-resolved probabilities, field reconstruction |
| Relative phase | Photon/source | Frozen source phase; phase sweep **planned** | Controls interference between source components and modal phase | Reuse accepted modes; repeat phase-sensitive overlap and reconstruction | \(\arg c_m\), complex \(f_m\), interference and space-time amplitude |
| Spectral bandwidth | Photon/source | Frozen spectrum; bandwidth sweep **planned** | Sets temporal/longitudinal photon extent | Reuse accepted modes on the accepted spectral grid; repeat projection and reconstruction | Complex \(f_m(\omega)\), modal probabilities, radiation residual, space-time amplitude |
| Mesh order and size | Numerical | Accepted scale `0.75`, order 1; mesh/order studies **executed** | Controls bulk and interface discretization error | Re-solve the unchanged case on a refinement sequence | Eigenvalue/field convergence, mode count stability, overlaps, flux and probability residuals |
| Local corner/interface refinement | Numerical | Frozen refinement rule; local convergence **required** | Resolves discontinuous interfaces and corner fields | Re-solve with independently refined interface/corner meshes | Corner-field convergence, complex fields, \(\beta_m\), area, confinement, overlaps |
| Domain and PML | Numerical | Finite-domain scale study **executed**; PML study still planned | Controls open-boundary truncation and leakage estimates | Re-solve the unchanged physical case while varying domain/PML | Complex \(\beta_m\), leakage/radiation stability, field decay, flux closure |
| Eigenvalue search window, requested mode count, eigensolver tolerance, and bound/leaky classification rule | Numerical | Frozen values and classification threshold; window/count/tolerance convergence **required** | Control spectral coverage, complete mode enumeration, eigenpair accuracy, and consistent retention | Widen the search window, increase requested modes, and tighten tolerances with identical physical inputs; reapply the frozen classification rule | Complete guided-mode count, bound/leaky labels, eigenpair residuals, missing/duplicate-mode audit |
| Spectral samples | Numerical | Frozen wavelength grid; refinement **required** | Controls derivatives, bandwidth integrals, and time reconstruction | Repeat spectral solution/projection on refined grids | Group-index, complex-amplitude, probability, and space-time convergence |

**Controlled cases:** square and high-aspect-ratio; single-mode, multimode, and
near cutoff; quasi-TE and quasi-TM; polarization splitting; symmetric and
asymmetric cladding; sharp and rounded corners; lossless and lossy; and matched
and mismatched source.

**Required outputs:** all complex vector components
\((E_x,E_y,E_z,H_x,H_y,H_z)\); complete guided-mode count; \(\beta_m\);
effective and group indices; polarization fractions; effective area;
confinement; longitudinal Poynting flux; complex full-vector overlaps and
photon amplitudes; reconstructed space-time amplitude; and distinct
leakage/radiation and material-absorption diagnostics. A uniform-guide
eigensolve does not itself determine reflection; any separate launch or
discontinuity calculation must report reflected power independently.

**Implementation status:** **implemented**. The accepted full-vector FEM
modes, figures, source projection, five production sweeps, and numerical
convergence evidence are linked above. Loss, PML-derived leakage, launch
reflection, anisotropy, and broader maps remain outside this accepted result.

<details>
<summary>Complete Experiment 1C parameter-study procedure</summary>

1. Select the physical platform and freeze the complete versioned baseline
   file listed above before constructing or running a model.
2. Converge the full-vector solver for that unchanged baseline: refine mesh
   order/size and corners/interfaces, domain and PML, requested mode count,
   eigenpair tolerance, and spectral sampling until declared observables meet
   explicit tolerances.
3. After every device or wavelength change, rebuild the cross-section and
   material tensors, enumerate the full requested spectrum, retain every
   guided solution, and classify quasi-TE/quasi-TM content without discarding
   longitudinal or complex field components.
4. Perform one-at-a-time sweeps with all other physical, source, and numerical
   controls fixed. Produce selected width--height, aspect-ratio--wavelength,
   and index-asymmetry maps and track cutoff and polarization splitting.
5. For source-only changes at accepted frequencies, reuse only the converged
   normalized vector modes and repeat the complex power/reciprocity overlap
   for the full Jones field and both electric and magnetic components.
6. Form \(f_m(\omega)\), close the guided and radiation/leakage probability
   accounting, keep absorption separate, and reconstruct the space-time
   photon with complex phase retained. Report reflection separately only when
   a launch/discontinuity model has actually been solved.
7. Export parameter-tagged geometry, meshes, convergence histories, complete
   complex modes, classifications, overlaps, ledgers, and required figures;
   label uncomputed grid points as planned rather than interpolated results.

</details>

## 1.5 Experiment 1D — triangular dielectric waveguide

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless sharp triangle has base `0.8 um`, height `0.5 um`,
orientation `0 deg`, nominal corner radius zero, core index `2.0`, cladding
index `1.44`, and vacuum wavelength `1.55 um`. Its exact vertices are stored
with the accepted JSON/mesh. The full-vector FEM uses accepted mesh scale
`0.75`, element order 1, and a centred unit-forward-power Gaussian with waists
`(0.45,0.3) um`, Jones vector `(1+0j,0+0j)`, and the stored phase-reference
convention.

Represent the triangle by base width, height, apex or sidewall angles,
orientation, corner rounding, core/cladding indices, and wavelength. Save the
exact vertex coordinates in the parameter file.

Solve the same full-vector uniform-guide Maxwell equation and dielectric
interface conditions used for the rectangular guide. Document whether the
triangle has a usable symmetry plane and how sharp or rounded corners are
represented in \(\varepsilon(x,y)\).

<details>
<summary>Why corner geometry is part of the equation definition</summary>

A mathematically sharp vertex and a fabricated rounded vertex define different
permittivity fields. They can produce different local fields, meshing
requirements and polarization properties, so corner rounding cannot be left as
an undocumented plotting choice.

</details>

### Stage 2 — Solve and calculate the allowed modes

The accepted 4,628-triangle solve retained two bound modes. The principal
quasi-TE mode has `beta=6.10280160137022+0j rad/um`,
`n_eff=1.5055011144291677+0j`, TE fraction `0.9873625516830076`, effective
area `1.2804907019654288 um^2`, core confinement `0.40669750989076026`,
power error zero, and algebraic residual `7.59773003697319e-14`. Mesh-,
domain-, and order-check drifts are `0.0002070075058349108`,
`3.909110936795024e-05`, and `0.0004379441249200422`; all seven stored gates
pass. The sharp and rounded core areas are `0.2`, `0.19909011904469595`, and
`0.19431324402934963 um^2`. These are area-controlled diagnostics; pointwise
corner-field convergence is not claimed.

Use full-vector FEM as the preferred reference because an unstructured mesh
represents oblique sides and rounded vertices naturally. Retain a Cartesian
FDE result only after a staircasing-convergence study.
For the declared baseline, solve enough candidate eigenpairs to enumerate the
complete retained mode set. Classify every mode by symmetry (only when the
geometry supports it), quasi-TE/quasi-TM content, and bound/leaky character;
normalize it with the declared vector inner product; and export every complex
electric and magnetic component, \(\beta_m\), and eigenpair residual. Converge
the modal inventory, eigenvalues, fields, normalization, and corner-field
quantities under local corner/facet refinement, bulk mesh refinement, domain,
PML, search-window, and requested-mode-count changes.

### Stage 3 — Define the photon and calculate its amplitudes

The accepted complex coefficients are `0.9398660717859384+0j` for the
principal quasi-TE mode and `-0.0008642937795172979+0j` for the retained
quasi-TM mode, with probabilities `0.8833482328943307` and
`7.470037373122954e-07`. The retained-basis ledger is source power
`1.0000000000000004 W`,
guided probability `0.883348979898068`, radiation-or-unrepresented probability
`0.116651020101932`, and closure error is zero. The remainder is missing basis
representation, not propagation attenuation or material loss.

Use the same normalized source family as the rectangular and circular
comparisons. Sweep source position, waist and polarization, then calculate the
complex full-vector overlap \(c_m(\omega)\), photon amplitudes \(f_m(\omega)\)
and one reconstructed finite-bandwidth wavepacket.

### Stage 4 — Generate the required pictures

Accepted, clickable production artifacts are the
[geometry](assets/experiments/ch01/triangular/1d_geometry.png),
[mode components](assets/experiments/ch01/triangular/1d_mode_components.png),
[intensity and Poynting flux](assets/experiments/ch01/triangular/1d_intensity_poynting.png),
[photon projection](assets/experiments/ch01/triangular/1d_photon_projection.png),
[corner and parameter sweeps](assets/experiments/ch01/triangular/1d_corner_parameter_sweeps.png),
[convergence](assets/experiments/ch01/triangular/1d_convergence.png),
[accepted JSON](assets/experiments/ch01/triangular/1d_results.json),
[field arrays](assets/experiments/ch01/triangular/1d_fields.npz), and the
[Gmsh mesh](assets/experiments/ch01/triangular/1d_mesh.msh).

Reproduce from `experiments/ch01_single_waveguide/triangular` with
`python run_1d.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch01/triangular --profile production`.

Field plots must show the triangular material boundary exactly. Plot field
concentration near every corner and demonstrate whether it converges under
local mesh refinement. Include all common geometry, vector-mode,
photon-amplitude and convergence figures.

### Stage 5 — Study parameters and determine function

Production executed base-width `[0.7,0.8,0.9] um`, height `[0.4,0.5,0.6] um`,
corner-radius `[0,0.02,0.05] um`, orientation `[-10,0,10] deg`, and horizontal
source-offset `[-0.25,0,0.25] um` sweeps. Mesh, domain, and element-order
studies also ran. The accepted centre point passes every predeclared gate; its
near-area comparison is neither an equal-geometry nor a fabricability claim.

**Still planned / non-goals:** no PML leakage, no material loss, no interface reflection, and no 2B scattering is inferred. Pointwise corner-field convergence also remains outside the accepted claim.

**Accepted numerical baseline:** the versioned parameter file freezes the
parameter file containing either exact vertices or base, height, and angles;
orientation; corner radius; core, cladding, and substrate indices; wavelength
grid; material loss; the complete complex source definition; mesh, domain,
PML; eigenvalue search window; requested mode count; eigensolver tolerances;
and the bound/leaky classification rule. The generated exact vertex
coordinates are part of the accepted run record; values and sweep ranges for
the accepted claim come only from that record.

Device and wavelength changes require the exact geometry and full-vector
operator to be rebuilt and all guided modes to be enumerated, normalized, and
classified again. Source-only changes at accepted frequencies reuse the
accepted modes and repeat the complex full-vector overlap. Numerical changes
repeat an unchanged physical/source case to test convergence.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Base width | Device | `0.8 um`; `[0.7,0.8,0.9] um` production sweep **executed** | Sets horizontal extent, area, cutoff, and confinement | Regenerate/store exact vertices, remesh, enumerate/classify all vector modes, then re-project | Mode count, cutoff, complex fields, \(\beta_m\), indices, area, confinement, overlaps |
| Height | Device | `0.5 um`; `[0.4,0.5,0.6] um` production sweep **executed** | Sets vertical extent, aspect ratio, and apex geometry | Regenerate/store exact vertices, remesh, enumerate/classify all modes, then re-project | Mode count, cutoff, complex fields, \(\beta_m\), indices, area, confinement, overlaps |
| Apex and sidewall angles | Device | Frozen-file values; angle sweep/map **planned** | Set facet orientation, vertex concentration, and symmetry | Rebuild exact boundary and local corner mesh; enumerate/classify all modes and re-project | Complex fields, symmetry/polarization class, corner concentration, \(\beta_m\), amplitudes |
| Orientation | Device | `0 deg`; `[-10,0,10] deg` production sweep **executed** | Changes symmetry relative to substrate and source polarization | Rotate the exact material boundary; remesh, solve/classify all modes, and re-project | Complex fields, splitting, classification, confinement, complex overlaps |
| Exact vertices | Device geometry record | Frozen coordinates required for every case; coordinate perturbations only if declared | Define the permittivity interfaces without geometric ambiguity | Rebuild geometry from recorded coordinates and remesh; solve all modes and re-project | Reproducible geometry, mesh tags, complex modes, geometry-sensitive observables |
| Corner radius | Device | `0 um`; `[0,0.02,0.05] um` production sweep **executed**; pointwise corner convergence not claimed | Regularizes vertices and changes local field concentration | Rebuild rounded/sharp boundary with local refinement; solve/classify all modes and re-project | Corner-field concentration and convergence, \(\beta_m\), area, confinement, amplitudes |
| Core, cladding, and substrate indices | Device | Frozen material definitions; matched-material comparisons and contrast sweeps **planned** | Set guidance, substrate asymmetry, leakage, and polarization mixing | Rebuild all material regions; enumerate/classify all modes and re-project | Mode count, complex fields, \(\beta_m\), indices, confinement, flux, leakage/radiation diagnostics |
| Vacuum wavelength \(\lambda_0\) | Device-response grid and source central frequency | Frozen wavelength grid; cutoff-resolving sweep **planned** | Changes normalized geometry, cutoff, dispersion, and source centre | At every wavelength update materials/operator, enumerate/classify and normalize all modes, then re-project | Mode count, cutoff, \(\beta_m\), effective/group indices, fields, complex amplitudes, wavepacket |
| Material dispersion | Device | Frozen material functions; nondispersive control **planned** | Adds material contribution to spectral/group response | Recalculate material models and complete mode set at each wavelength, then re-project | Dispersive \(\beta_m\), effective/group indices, complex \(f_m\), space-time amplitude |
| Absorption | Device | Frozen loss model; lossless/lossy control **planned** | Produces material attenuation distinct from leakage/radiation | Solve the non-Hermitian problem with the common Stage 2 left/right reciprocity product, export its adjoint data, then re-project | Complex \(\beta_m\), left/right modes, \(N_m\), reconstructed-field power, leakage/radiation, absorption, amplitudes |
| Two-dimensional source waists | Photon/source | Frozen \((\sigma_x,\sigma_y)\); matched/mismatched sweep **planned** | Control spatial matching to asymmetric vector modes | Reuse accepted modes at fixed frequencies; repeat complex full-vector overlap | Complex overlaps and photon amplitudes, modal probabilities, radiation residual, wavepacket |
| Source position | Photon/source | Centred; horizontal `[-0.25,0,0.25] um` production sweep **executed**; vertical sweep planned | Selects or mixes spatial/symmetry classes and probes alignment | Reuse accepted modes; repeat complex full-vector overlap | Mode-resolved complex amplitudes/phases, probabilities, radiation residual |
| Polarization/Jones vector | Photon/source | Frozen complex Jones vector; quasi-TE/quasi-TM sweep **planned** | Selects vector channels relative to triangle orientation | Reuse accepted modes; repeat full-vector power/reciprocity overlap | Complex overlaps, polarization-resolved probabilities, reconstructed fields |
| Relative phase | Photon/source | Frozen source phase; phase sweep **planned** | Controls interference and the phase of populated modes | Reuse accepted modes; repeat phase-sensitive overlap and reconstruction | \(\arg c_m\), complex \(f_m\), interference, space-time amplitude |
| Spectral bandwidth | Photon/source | Frozen spectrum; bandwidth sweep **planned** | Sets temporal/longitudinal photon extent | Reuse accepted modes on the accepted spectral grid; repeat projection/reconstruction | Complex \(f_m(\omega)\), probabilities, radiation residual, space-time amplitude |
| Mesh order and size | Numerical | Accepted scale `0.75`, order 1; mesh/order studies **executed** | Controls bulk and facet discretization error | Re-solve the unchanged case on a refinement sequence | Eigenvalue/field convergence, mode count stability, overlaps, flux closure |
| Local corner refinement | Numerical | Frozen refinement rule; per-vertex convergence **required** | Resolves singular or strongly concentrated corner fields | Refine each corner independently and jointly with physical inputs fixed | Corner-field concentration and convergence, \(\beta_m\), area, confinement, overlaps |
| Domain and PML | Numerical | Finite-domain scale study **executed**; PML study still planned | Control open-boundary truncation and leakage estimates | Re-solve the unchanged physical case while varying domain/PML | Complex \(\beta_m\), leakage/radiation stability, decay, flux closure |
| Eigenvalue search window, requested modes, eigensolver tolerance, and bound/leaky classification rule | Numerical | Frozen values and classification threshold; window/count/tolerance convergence **required** | Control spectral coverage, complete mode enumeration, eigenpair accuracy, and consistent retention | Widen the search window, increase requested modes, and tighten tolerances with identical physical inputs; reapply the frozen classification rule | Complete guided-mode count, bound/leaky labels, residuals, missing/duplicate-mode audit |
| Spectral samples | Numerical | Frozen wavelength grid; refinement **required** | Control derivatives, bandwidth integrals, and time reconstruction | Repeat spectral solution/projection on refined grids | Group-index, complex-amplitude, probability, and space-time convergence |

**Controlled cases:** matched-area comparisons with circular and rectangular
guides; sharp and rounded vertices; orientation changes; symmetric and
asymmetric placement; single-mode and multimode; quasi-TE and quasi-TM;
lossless and lossy; and matched and mismatched source.

**Required outputs:** complete complex vector modes and all field components;
guided-mode count; symmetry and polarization classification; \(\beta_m\);
effective and group indices; effective area; confinement; corner-field
concentration and its convergence; longitudinal Poynting flux; complex
full-vector overlaps and photon amplitudes; reconstructed space-time
amplitude; and distinct leakage/radiation and material-absorption channels.
A uniform-guide eigensolve does not determine reflection; any separate launch
or discontinuity model must report reflected power as its own channel.

**Implementation status:** **implemented**. The accepted full-vector FEM
modes, figures, source projection, five production sweeps, sharp/rounded area
diagnostics, and numerical convergence evidence are linked above. Loss,
PML-derived leakage, launch reflection, pointwise corner convergence, and
broader matched-area comparisons remain outside this accepted result.

<details>
<summary>Complete Experiment 1D parameter-study procedure</summary>

1. Select the physical platform, freeze the complete versioned baseline, and
   store exact vertices (including those derived from base, height, and
   angles) before constructing or running the model.
2. Converge the full-vector solver for the unchanged baseline, with particular
   attention to independent and joint refinement of every corner, then mesh
   order/size, domain/PML, requested mode count, eigenpair tolerance, and
   spectral sampling.
3. After every geometry, material, orientation, or wavelength change, rebuild
   the exact boundary and material model, enumerate the full requested
   spectrum, retain every guided mode, and classify symmetry and quasi-TE/TM
   content using all complex field components.
4. Perform one-at-a-time sweeps with all other physical, source, and numerical
   controls fixed. Produce selected base--height, angle--corner-radius, and
   orientation--polarization maps while tracking cutoff, splitting, and
   corner-field convergence.
5. Make matched-area comparisons with circular and rectangular guides only
   with identical material definitions, wavelength, source, normalization,
   and convergence criteria; label the physical differences that remain.
6. For source-only changes at accepted frequencies, reuse only converged
   normalized modes and repeat the complex full-vector overlap. Form
   \(f_m(\omega)\) and reconstruct the photon with phase retained.
7. Close guided and radiation/leakage probability accounting, keep absorption
   separate, and report reflection separately only if a launch/discontinuity
   problem has actually been solved.
8. Export parameter-tagged vertices, materials, meshes, convergence histories,
   complete complex modes, classifications, projections, loss ledgers, and
   required figures; label all uncomputed cases as planned.

</details>

## 1.6 One-waveguide comparison

After Experiments 1A–1D, generate this table from the numerical data:

| Geometry | Baseline ID | Controlled case | Parameter set and class | Mode count | Mode | \(n_{\rm eff}\) | \(n_g\) | Bound/leaky | Effective area | Core confinement | Source conditions | \(|c_m|^2\) | \(\arg c_m\) | Solver, mesh and convergence |
|---|---|---|---|---:|---|---:|---:|---|---:|---:|---|---:|---:|---|

Controlled comparisons must isolate core area, boundary shape, aspect ratio,
corner rounding, material/index contrast, wavelength, source mismatch, and
polarization. A matched-shape comparison keeps the physical platform, core
area, wavelength, source, normalization, and convergence criteria fixed unless
one of those quantities is the declared variable. Geometries using different
physical platforms must not be compared as though shape were the only changed
variable.

## 1.7 Chapter 1 completion gate

- [ ] Circular scalar and full-vector results agree within a declared,
  convergence-supported tolerance.
- [ ] Slab code reproduces the recorded \(\beta_0,n_{\rm eff},c_0\) values.
- [ ] Rectangular and triangular full-vector modes have converged.
- [ ] Every field figure contains a visible geometry boundary and correct
  units.
- [ ] Every complex field and modal amplitude retains phase information.
- [ ] Photon projection uses identical source conditions across comparison
  geometries.
- [ ] Nonguided residual, reflection, and absorption are not conflated.
- [ ] Versioned baseline files identify every accepted 1A--1D comparison case.
- [ ] Every parameter symbol has a value or range, unit, and fixed-control
  declaration.
- [ ] Every parameter is classified as device, photon/source, or numerical.
- [ ] Roots and the complete mode set are recomputed, normalized, and
  classified after every device or evaluated-frequency change.
- [ ] Cutoff and complete mode-count changes are tracked for every controlled
  geometry, material, and wavelength case.
- [ ] Result exports are tagged with the baseline ID and full parameter set.
- [ ] All figures and tables are regenerated by code or a reproducible solver
  export workflow.

# Chapter 2 — Two-waveguide experiments

## 2.1 Experiment 2A — uniform pair of straight waveguides

Status: implemented. The production result record is accepted.

### Stage 1 — Present the complete equation and conditions

The accepted lossless pair contains two `0.66 um` by `0.3 um` 1C-derived
cores, with edge gap `0.3 um`, core index `2.0`, cladding index `1.44`, and
vacuum wavelength `1.55 um`. The conforming full-vector FEM uses accepted
mesh scale `0.75`, element order 1, and eight requested candidate modes. The
quasi-TE photon input is localized in guide A with complex channel vector
`(1+0j,0+0j)` and zero relative phase; unit forward power and stored parity/
phase conventions are used throughout.

Place two verified Chapter 1 waveguides in a common cross-section with gap
\(g\). The two cores and surrounding material form one Maxwell eigenproblem.
Use the same uniform-guide Maxwell equation, material-interface conditions,
outer boundary and normalization convention verified in Chapter 1.

### Stage 2 — Solve and calculate the allowed modes

The accepted common mesh has 7,078 triangles. The retained even and odd
global modes have `n_eff=1.4763795150556487+0j` and
`1.5429124100224565+0j`, propagation constants
`beta=5.984752307624888+0j rad/um` and `6.254454570914932+0j rad/um`, and
full-vector mirror overlaps `0.9996668970401745+0j` and
`-0.9998649820073944+0j`. Both modes carry `1+0j W`; their power errors are
zero and algebraic residuals are `6.061903213817046e-14` and
`5.360729906485363e-14`. The isolated guide-A
and guide-B effective indices are `1.5128743345760431` and
`1.5128746705149625`, a difference of `3.3593891934913245e-07`; their maximum
difference from the accepted 1C principal value is
`8.540017137459444e-05`. Mesh-, domain-, and order-check drifts are
`0.0002646480995671663`, `0.0001978415052967808`, and
`0.0005884361415686712`. All ten top-level acceptance gates pass.

For an identical pair whose complete cross-section, material tensors, outer
boundary, and PML are mirror symmetric, calculate the true global even and odd
supermodes

\[
\mathbf e_+(x,y),\ \beta_+,
\qquad
\mathbf e_-(x,y),\ \beta_-.
\]

For the declared baseline, solve and track the complete retained global
eigenmode set, classify each mode as guided/leaky and by polarization and any
valid symmetry, normalize all modes under one declared inner product, and
export every complex field component, propagation constant, and eigenpair
residual. Verify the modal inventory, fields, and eigenvalues under mesh,
gap-interface, domain, PML, search-window, and requested-mode-count
refinement. For a detuned or otherwise asymmetric pair, solve and track the
global supermodes without assigning even/odd parity labels.

### Stage 3 — Define the photon and calculate its amplitudes

The accepted localized model has `beta_A=6.119603439269914 rad/um`,
`beta_B=6.1196034392699135 rad/um`, `kappa=0.13485113164506213 rad/um`, and
`delta=4.440892098500626e-16 rad/um`. It therefore gives
`L_50:50=5.824186670265941 um` and symmetric full-transfer length
`11.64837334053188 um`. Its Gram deviation is
`1.0829476385133901e-06`, two-state FEM-basis residual is
`1.72060903636825e-08`, stored full-global/reduced discrepancy is
`7.857993049551866e-07`, and every localized gate passes. The accepted
localized input coefficients are `1+0j` in guide A and `0+0j` in guide B,
with probabilities `1` and `0`. The full channel ledger is desired-guide
power `1.0`, unwanted-guided power `0.0`, leaky-or-radiative probability
`0.0`, absorption `0.0`, numerical residual `0.0`, and closure `1.0`.
In the stored `[even,odd]` row order, the localized-basis columns are
`(0.707107114265717+0j,0.7071069895815031+0j)` and
`(-0.707106448107636+0j,0.7071065727919454+0j)`. Their artifact-derived sign
signature is `u_A≈(+e_even+e_odd)/sqrt(2); u_B≈(-e_even+e_odd)/sqrt(2)`.

For the identical mirror-symmetric Hermitian case, construct the localized
guide-like basis only after normalizing both global supermodes under the same
inner product:

\[
\mathbf u_a\simeq\frac{\mathbf e_++\mathbf e_-}{\sqrt2},
\qquad
\mathbf u_b\simeq\frac{-\mathbf e_++\mathbf e_-}{\sqrt2}.
\]

For an asymmetric, nonorthogonal, lossy, or strongly coupled pair, use the
declared localized-basis construction and validation in Stage 5 rather than
assuming these parity combinations.

For initial excitation localized in guide \(a\), verify

\[
P_a(z)=\cos^2\left(\frac{\Delta\beta z}{2}\right),
\qquad
P_b(z)=\sin^2\left(\frac{\Delta\beta z}{2}\right),
\qquad
\Delta\beta=\beta_+-\beta_-.
\]

The first 50:50 and complete-transfer lengths are

\[
L_{50:50}=\frac{\pi}{2|\Delta\beta|},
\qquad
L_{\rm transfer}=\frac{\pi}{|\Delta\beta|}.
\]

### Stage 4 — Generate the required pictures

Accepted, clickable production artifacts are the
[geometry](assets/experiments/ch02/uniform_pair/2a_geometry.png),
[global supermodes](assets/experiments/ch02/uniform_pair/2a_global_supermodes.png),
[localized basis](assets/experiments/ch02/uniform_pair/2a_localized_basis.png),
[transfer](assets/experiments/ch02/uniform_pair/2a_transfer.png),
[gap and wavelength sweeps](assets/experiments/ch02/uniform_pair/2a_gap_wavelength_sweeps.png),
[convergence](assets/experiments/ch02/uniform_pair/2a_convergence.png),
[accepted JSON](assets/experiments/ch02/uniform_pair/2a_results.json),
[field arrays](assets/experiments/ch02/uniform_pair/2a_fields.npz), and the
[Gmsh mesh](assets/experiments/ch02/uniform_pair/2a_mesh.msh).

Reproduce from `experiments/ch02_two_waveguides/uniform_pair` with
`python run_2a.py --parameters baseline_parameters.json --output-dir ../../../assets/experiments/ch02/uniform_pair --profile production`.

Required figures include the permittivity map, localized basis fields,
gap-region evanescent fields, global propagation-constant splitting, and
\(P_a(z),P_b(z)\). Signed even/odd fields and \(\beta_\pm\) labels are required
only for the identical mirror-symmetric case; detuned cases instead show the
corresponding global supermodes without parity labels.

### Stage 5 — Study parameters and determine function

Production executed edge-gap `[0.25,0.3,0.4,0.6,0.8] um`, width-mismatch
`[-0.04,0,0.04] um`, wavelength `[1.5,1.55,1.6] um`, and relative-phase
`[0,1.5707963267948966,3.141592653589793] rad` sweeps, plus mesh, domain, and
element-order studies. At mismatch `-0.04 um`,
`delta=0.01643372211344518 rad/um` and maximum transferable power is
`0.9864099018026289`; at `+0.04 um`,
`delta=-0.016053566188150015 rad/um` and the maximum is
`0.9849678096681519`. Both cases pass their localized gates, and neither is
assigned a fictitious full-transfer length.

**Still planned / non-goals:** no PML leakage, no material loss, no interface reflection, and no finite-device 2B scattering is inferred from this uniform-pair eigenproblem.

**Satisfied baseline gate:** Experiment 2A identifies guide A as the accepted
1C rectangular guide and stores a separate complete guide-B geometry/material
record. The accepted record also gives the edge-to-edge gap
\(g\), transverse alignment, wavelength-dependent material dispersion and
loss, the source localized-guide basis, polarization, complex phase and
spectrum, and the domain, mesh, PML, requested mode count, eigenvalue search
window, bound/leaky classification rule, normalization, and eigensolver
tolerance. The accepted gap and mismatch grids are stored explicitly; no
finite scattering-device length or loss channel is inferred.

Device parameters change the common two-guide Maxwell eigenproblem, so every
affected global mode must be solved, classified, normalized, and tracked
again. Photon/source parameters change the prepared state and reuse an
accepted global-mode set when the device and sampled frequencies are
unchanged. Numerical parameters test convergence with the physical baseline
fixed; they do not define a new device. Wavelength and material-response
changes require new eigenmode solutions at every affected spectral sample.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Guide-A isolated geometry | Device | Accepted 1C `0.66 x 0.3 um` guide; isolated solve **executed** | Fixes the reference core shape, size, orientation, and cladding layout | Rebuild both the isolated-A and common pair problems; solve, classify, normalize, and track the modes | Isolated and global complex modes, \(\beta\), effective area, confinement, basis overlaps |
| Guide-A material parameter set | Device | Accepted 1C lossless `2.0/1.44` index model; frequency-grid solves **executed** | Fixes the reference index contrast and material tensors | Re-solve isolated A and the full pair over the frequency grid | Complex \(\beta_a\), global \(\beta_m\), modal fields |
| Guide-B isolated geometry | Device | Independent accepted `0.66 x 0.3 um` record; width-mismatch sweep **executed** | Establishes whether the pair is identical or geometrically detuned | Rebuild isolated B and the common pair; solve and track the complete mode set | Complex \(\beta_b\), global modes, detuning, localized-basis transformation |
| Guide-B material parameter set | Device | Independent accepted lossless `2.0/1.44` record | Establishes material symmetry or detuning | Re-solve isolated B and the global pair at every sampled frequency | Complex \(\beta_b\), global modes, detuning |
| Edge-to-edge gap \(g\) | Device | `0.3 um`; `[0.25,0.3,0.4,0.6,0.8] um` production sweep **executed** | Controls evanescent overlap and supermode splitting | Rebuild the pair and re-solve, normalize, classify, and track all global modes; do not assume a two-state reduction in strong coupling | \(\Delta\beta\), projected \(G,B\), onsite constants, \(\kappa\), basis-validity residual, full-global-mode evolution, transfer curves and gap-field convergence |
| Transverse alignment | Device | Relative lateral/vertical offsets and orientation must be frozen; sweeps **planned** | Controls symmetry, overlap, and polarization mixing | Rebuild the pair; re-solve isolated references if their coordinate definitions change, then all global modes | **Planned:** global modes, basis overlaps, parasitic conversion, maximum transfer |
| Deliberate size/index mismatch | Device | Zero baseline; `[-0.04,0,0.04] um` width-mismatch production sweep **executed** | Creates isolated-guide propagation-constant detuning | Re-solve both isolated guides and the complete global mode set | \(\delta\), \(\Omega\), full-supermode evolution and attainable maximum transfer |
| Vacuum wavelength \(\lambda\) | Device-response grid and photon central frequency | `1.55 um`; `[1.5,1.55,1.6] um` production sweep **executed** | Changes isolated and global propagation constants, coupling, and group response | Re-solve isolated and global modes at each frequency, then re-project the source | Complex \(\beta(\omega)\), group indices, \(\kappa(\omega)\), bandwidth and photon amplitudes |
| Material dispersion | Device | Complete \(\epsilon(\omega)\), and \(\mu(\omega)\) if used, must be frozen; dispersive study **planned** | Contributes to phase, group index, detuning, and coupling bandwidth | Re-evaluate materials and re-solve all isolated/global modes at every frequency | **Planned:** dispersive \(\beta\), group indices, \(\delta\), \(\kappa\), wavepacket evolution |
| Material anisotropy | Device | Tensor orientation and entries required if relevant; comparison **planned** | Can split or mix polarization channels and remove simple parity labels | Re-solve the vector isolated and global eigenproblems with the tensor model | **Planned:** vector modes, polarization conversion, complex coupling matrix |
| Material absorption | Device | Loss model must be frozen; lossless/lossy comparison **planned** | Produces absorption distinct from leaky/radiative attenuation | Re-solve with the common Stage 2 left/right reciprocity normalization and evaluate the driven loss ledger | **Planned:** complex \(\beta\), left/right modes, \(N_m\), reconstructed-field power, attenuation, absorbed power and channel-resolved evolution |
| Excited localized guide | Photon/source | Guide A, guide B, or a declared superposition must be frozen; alternatives **planned** | Selects the localized input basis state | Reuse accepted modes and repeat the complex basis projection/evolution | **Planned:** localized-basis coefficients and complex amplitudes versus \(z\) |
| Complex relative input amplitudes and phase | Photon/source | `(1+0j,0+0j)` baseline; `[0,pi/2,pi] rad` phase sweep **executed** | Controls coherent interference between localized channels | Reuse accepted modes and apply the new input vector | Complex channel amplitudes, powers, relative phase and detection amplitude |
| Polarization | Photon/source | Prepared vector polarization and modal-channel convention must be frozen; cases **planned** | Selects polarization-preserving or mixing channels | Reuse vector modes if the channel exists; otherwise expand and re-solve the requested mode set before projection | **Planned:** polarization-resolved amplitudes, desired and unwanted guided conversion |
| Source spectrum and bandwidth | Photon/source | Complex spectral envelope, carrier, bandwidth, and normalization must be frozen; narrow/broadband cases **planned** | Sets coherent frequency weighting and space-time extent | Reuse accepted modes on the covered grid; solve additional frequencies if the spectrum extends beyond it | **Planned:** \(f_m(\omega)\), bandwidth, dispersion and space-time detection amplitude |
| Mesh and interface/gap refinement | Numerical | Accepted scale `0.75`; mesh study **executed** | Controls high-index interfaces and the evanescent gap field | Repeat isolated/global solves with physical inputs fixed and compare tracked modes | Convergence of \(\beta\), \(\Delta\beta\), overlaps and residuals |
| Domain and PML | Numerical | Finite-domain scale study **executed**; PML study still planned | Separates bound modes from boundary-sensitive leaky solutions | Repeat the complete eigenproblem and bound/leaky classification | Modal drift and boundary sensitivity; no PML leakage claim |
| Requested modes, search window, classification, normalization, and eigensolver tolerance | Numerical | Eight requested modes with stored rules; tracking and order study **executed** | Prevents missing, mislabeling, or inconsistently scaling global modes | Re-solve and track the complete candidate set; reclassify and renormalize under one inner product | Complete retained inventory, complex \(\beta_m\), orthogonality and tolerance records |
| Spectral samples | Numerical | Frequency spacing/interpolation rule must be frozen; refinement **planned** | Controls derivatives, bandwidth, and wavepacket reconstruction | Solve modes at added samples and repeat spectral reconstruction | **Planned:** converged group indices, transfer bandwidth, group delay and space-time amplitudes |

Declare the localized basis
\(U=(\mathbf u_a,\mathbf u_b)\), obtained from the converged global pair modes
by a stated localization transform or by another explicit construction. Its
ordering and phase convention are part of the exported model. For an
orthonormal localized basis in the ideal lossless Hermitian reduction, project
the propagation operator \(\hat B\):

\[
B_{ij}=\langle \mathbf u_i,\hat B\mathbf u_j\rangle,
\qquad
\tilde\beta_a=B_{aa},\quad
\tilde\beta_b=B_{bb},\quad
\kappa=B_{ab}.
\]

The resulting propagation matrix is

\[
\mathbf B_{\rm loc}=
\begin{pmatrix}
\tilde\beta_a & \kappa\\
\kappa^* & \tilde\beta_b
\end{pmatrix}
=
\begin{pmatrix}
\bar\beta+\delta & \kappa\\
\kappa^* & \bar\beta-\delta
\end{pmatrix},
\qquad
\bar\beta=\frac{\tilde\beta_a+\tilde\beta_b}{2},
\qquad
\delta=\frac{\tilde\beta_a-\tilde\beta_b}{2},
\qquad
\Omega=\sqrt{|\kappa|^2+\delta^2}.
\]

For a nonorthogonal localized basis, also export the Gram matrix and solve the
projected generalized problem

\[
G_{ij}=\langle\mathbf u_i,\mathbf u_j\rangle,
\qquad
B\mathbf c=\beta G\mathbf c.
\]

Orthogonalize this basis or use its generalized evolution before invoking any
simple two-mode power formula. The isolated-guide values
\(\beta_a^{\rm iso}\) and \(\beta_b^{\rm iso}\) are only weak-coupling
approximations to \(\tilde\beta_a\) and \(\tilde\beta_b\); check and report
their discrepancy rather than setting the onsite entries equal to them.
Likewise, \(\kappa\) comes from the declared projected basis model and is not
half the detuned global-supermode splitting.

For an identical, transversely mirror-symmetric pair, the global eigenmodes
are true even and odd modes \((\mathbf e_+,\mathbf e_-)\), with propagation
constants \((\beta_+,\beta_-)\). Only in this symmetric Hermitian limit, with
the localized-basis phases chosen consistently with the parity convention,

\[
\Delta\beta=\beta_+-\beta_-,
\qquad
\kappa=-\frac{\Delta\beta}{2}=\frac{\beta_--\beta_+}{2}>0,
\]

\[
P_a(z)=\cos^2\!\left(\frac{\Delta\beta z}{2}\right),
\qquad
P_b(z)=\sin^2\!\left(\frac{\Delta\beta z}{2}\right),
\]

\[
L_{50:50}=\frac{\pi}{2|\Delta\beta|},
\qquad
L_{\rm transfer}=\frac{\pi}{|\Delta\beta|}.
\]

so that this accepted transform gives positive signed \(\kappa\); without that
basis-phase convention, only the corresponding magnitude relation is
invariant. These parity labels and
ideal power laws must not be applied to a mismatched pair.

For the lossless Hermitian detuned model defined by \(\mathbf B_{\rm loc}\),
with \(\Omega\) defined above, an input localized entirely in guide \(a\) has

\[
P_b(z)=\frac{|\kappa|^2}{\Omega^2}\sin^2(\Omega z).
\]

Consequently, for \(\Omega>0\), the operational maximum over propagation
distance and its first occurrence are

\[
P_{b,\max}=\max_z P_b(z)=\frac{|\kappa|^2}{\Omega^2},
\qquad
z_{b,\max}^{(1)}=\frac{\pi}{2\Omega}.
\]

Thus nonzero real detuning limits the ideal maximum below unity. The detuned
global eigenmodes are not generally even/odd, their reduced-model eigenvalue
half-splitting is \(\Omega\) rather than \(\kappa\), and this prediction must
be checked against evolution in the complete global-supermode basis. With
absorption, leakage, unequal modal loss, or complex detuning, keep complex
propagation constants and amplitudes and use the full non-Hermitian evolution
rather than the lossless power formulas. Such eigenmodes follow the common
Stage 2 left/right reciprocity normalization and reconstructed-field power
rule.

For strong coupling, do not presume that two localized states span the
relevant global subspace or that isolated-guide propagation constants
approximate the onsite entries. Report the subspace/projection residual and
retain enough global modes to verify the evolution; if the two-state reduction
fails its declared tolerance, the strong-coupling result is the complete
global-mode evolution rather than the simple transfer formula.

**Controlled cases:** symmetric and detuned; weak and strong coupling; 50:50
and complete transfer only where physically achievable; single- and
multimode; polarization-preserving and polarization-mixing; narrowband and
broadband; and lossless and lossy.

**Required outputs:** the complete set of global complex supermodes with
guided/leaky classification and propagation constants; \(\Delta\beta\),
the declared localized-basis construction, \(G\), projected \(B\),
\(\tilde\beta_a\), \(\tilde\beta_b\), \(\kappa\), \(\delta\), and
\(\Omega\); the isolated-to-onsite discrepancy and basis-validity residual;
the complex localized-basis transformation; complex amplitudes versus \(z\);
maximum transfer and any physically attainable 50:50 or transfer lengths;
group indices; dispersion and bandwidth; and channel-resolved loss and
numerical-tolerance curves.
Desired-guide power, unwanted guided conversion, leaky/radiative power,
absorption, and numerical residual must remain separate. A uniform
cross-section eigenproblem does not determine finite-junction reflection or
device insertion loss; those must be computed and reported separately in 2B,
not inferred from 2A attenuation.

**Function/gate criterion:** accept a 2A coupling operating point only after
the isolated-guide baseline is reproduced, the complete relevant global mode
set, localized-basis construction, Gram/projected matrices, and onsite entries
are converged, the full-supermode evolution agrees with any claimed
coupled-mode approximation within a
threshold declared before the sweep, the requested split or transfer is
physically attainable, and channel accounting and device/numerical tolerance
curves meet their predeclared limits. Detuning-limited transfer must be
reported as a limitation, not relabeled as complete transfer.

**Implementation status:** **implemented**. The accepted isolated/global
modes, localized basis, Gram/projected matrices, transfer curves, four
production sweep families, detuned limitations, and numerical convergence
evidence are linked above. Finite-junction scattering, loss, PML-derived
leakage, and insertion/reflection results remain outside 2A.

<details>
<summary>Complete Experiment 2A parameter-study procedure</summary>

1. Freeze and tag the complete baseline, including the verified Chapter 1
   guide A, independent guide B, gap, alignment, material response, source,
   mode-search rules, normalization, and numerical settings.
2. Reproduce and converge each isolated-guide mode under the same frequency,
   boundary, and normalization conventions used for the pair.
3. Refine interfaces and the gap region, then extend the domain and PML until
   propagation constants, modal classification, overlaps, and loss terms meet
   declared tolerances.
4. After each device or frequency change, solve, classify, normalize, and
   track the complete relevant global mode set; do not track only the two
   modes expected from a simplified model.
5. Construct and export the localized basis from the global modes under one
   declared power or reciprocity normalization, retaining every complex
   coefficient. Export \(G\) and projected \(B\), orthogonalize or use the
   generalized evolution when \(G\ne I\), and compare projected onsite
   constants with isolated-guide approximations. Use parity combinations only
   for a verified symmetric pair.
6. Sweep one device parameter at a time, then perform the planned
   gap--wavelength and mismatch--gap maps with all other controls fixed.
7. Apply source-only amplitude, phase, polarization, and spectral changes to
   the accepted modal response; add new eigenmode solves only where the source
   requires unsolved frequencies or channels.
8. Compare the ideal symmetric or detuned coupled-mode prediction with direct
   propagation of the complete global-supermode expansion. In strong coupling
   report the basis/subspace residual and use the full global expansion when
   the two-state model fails; include multimode and non-Hermitian corrections
   when required.
9. Close the channel ledger without merging unwanted guided conversion,
   leaky/radiative power, absorption, or numerical residual; defer
   finite-junction reflection and insertion loss to Experiment 2B.
10. Export parameter-tagged modes, basis transformations, amplitudes, transfer
    metrics, spectra, convergence records, and status labels, marking all
    uncomputed entries as planned.

</details>

## 2.2 Experiment 2B — finite straight directional coupler

### Stage 1 — Present the complete equation and conditions

Attach uniform input and output waveguides to a finite coupling region. The
complete bidirectional single-mode model has four waveguide-end ports.
Declare the full three-dimensional permittivity, driven frequency-domain
Maxwell equation, port reference planes, incident-mode normalization, outer
PML and material-loss model.

### Stage 2 — Solve the port modes and driven Maxwell fields

At every frequency:

1. calculate and normalize the port eigenmodes;
2. excite each incident computational port mode separately;
3. solve the driven full-device Maxwell fields;
4. project outgoing fields onto every guided port mode;
5. assemble the full scattering matrix \(S(\omega)\);
6. extract the left-to-right computational block \(T(\omega)\);
7. separately record reflection, unwanted guided conversion, radiation, and
   absorption, retaining the cross-term data needed for coherent combinations
   of incident basis fields.

### Stage 3 — Define the photon and calculate its amplitudes

Apply the prepared photon spectrum through

\[
\mathbf f_{\rm out}(\omega)
=S(\omega)\mathbf f_{\rm in}(\omega).
\]

Use the output port modes for the output-region detection amplitude and the
driven frequency-domain fields for the detection amplitude inside the
nonuniform device.

For a coherent multi-port input, reconstruct both total fields,
\(\mathbf E=\sum_j a_j\mathbf E^{(j)}\) and
\(\mathbf H=\sum_j a_j\mathbf H^{(j)}\), or evaluate the equivalent exported
quadratic forms. Do not estimate radiation or absorption by summing the
single-input powers.

### Stage 4 — Generate the required pictures

Required figures include both driven internal fields, geometry-overlaid
propagation intensity, output-mode projections, complex \(S\)-parameter
magnitude and phase, wavelength response, and the complete power ledger.

### Stage 5 — Study parameters and determine function

**Baseline gate:** no Experiment 2B solve or sweep is accepted until it
inherits an accepted 2A guide platform and freezes a complete finite 3D
geometry: both guide parameter sets, edge-to-edge gap \(g\), coupling length
\(L\), transition length, input/output separation, and every taper, bend, or
control-point parameter. The same record must freeze the wavelength grid,
dispersion, anisotropy and loss; every port reference plane, mode ordering,
propagation direction, phase convention and power normalization; the source
input port/vector, polarization, relative phase and spectrum; and the mesh,
domain, PML, frequency sampling, solver tolerance and power-ledger tolerance.
Missing dimensions or conventions must be supplied and frozen before a solve;
no gap, length, transition, or platform value is invented here.

Any device/material or evaluated-frequency change requires re-solving the
port modes and every independent driven excitation needed for the full
scattering response. A new complex input-amplitude vector at frequencies that
have already been solved reuses the same complex matrix:

\[
\mathbf f_{\rm out}(\omega)
=S(\omega)\mathbf f_{\rm in}(\omega).
\]

Numerical-parameter changes repeat the affected port and driven-field solves
with the physical device fixed to demonstrate convergence. Source-only
changes can reuse \(S(\omega)\) only over its accepted channel and frequency
grid.

Any lossy or leaky port eigenmode follows the common Stage 2 left/right
reciprocity normalization, including exported adjoint conditions, \(N_m\), and
the checked \(\operatorname{Im}\beta\) sign. Physical device loss is assigned
by the driven coherent-input ledger below, not by \(|c_m|^2\).

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Accepted 2A platform and guide-A parameter set | Device | Specific accepted 2A guide and complete 3D continuation must be frozen; geometry studies **planned** | Defines one computational path and its transition into the coupling region | Rebuild the device; re-solve all port modes and every independent incident-channel field at each frequency | **Planned:** full complex \(S\), forward \(T\), internal fields and channel ledger |
| Guide-B parameter set | Device | Complete independent geometry/material set must be frozen; detuning studies **planned** | Defines the second path and symmetric or detuned operation | Rebuild device and ports; re-solve all independent driven excitations | **Planned:** complex \(S,T\), split, phase, detuning and unwanted guided conversion |
| Edge-to-edge gap \(g\) | Device | Must be frozen; one-at-a-time and gap--length sweeps **planned** | Controls coupling strength and finite-device splitting | Rebuild and solve all ports and incident channels over the frequency grid | **Planned:** complex \(S,T\), split, phase, insertion loss and tolerance maps |
| Coupling length \(L\) | Device | Must be frozen; 50:50/transfer studies and maps **planned** | Accumulates coupling phase and sets nominal transfer | Rebuild and re-solve every port/channel excitation | **Planned:** target-matrix error, split, relative phase, transfer and bandwidth |
| Transition length | Device | Must be frozen; transition sweep **planned** | Controls adiabaticity, reflection, radiation, and parasitic mode conversion | Rebuild and re-solve all incident channels | **Planned:** reflection, unwanted guided conversion, radiation, insertion loss, internal fields |
| Input/output separation | Device | Both end separations must be frozen; study **planned** | Defines uncoupled port placement and transition geometry | Rebuild device and re-solve port/driven fields | **Planned:** port overlap checks, complex \(S,T\), reflection and radiation |
| Taper, bend, and control-point parameters | Device | Every active parameter must be frozen, including a declared absence; perturbations **planned** | Fully specifies transitions and fabrication-sensitive shape | Rebuild device; re-solve all port modes if port cross-sections change and every driven excitation | **Planned:** internal fields, complex \(S,T\), loss channels and sensitivity curves |
| Wavelength/frequency grid | Device-response grid | Range and samples must be frozen; narrow/broadband response **planned** | Resolves spectral splitting, phase, loss, and delay | Re-solve port modes and all independent driven excitations at each added or changed frequency | **Planned:** \(S(\omega),T(\omega)\), bandwidth, phase and group delay |
| Material dispersion | Device | Complete frequency-dependent model must be frozen; comparison **planned** | Changes port modes, accumulated phase, coupling, and bandwidth | Re-evaluate materials and repeat every port/driven solve at each frequency | **Planned:** dispersive complex matrices, split, phase, delay and wavepackets |
| Material anisotropy | Device | Tensor entries/orientation required if relevant; polarization study **planned** | Can mix or split polarization channels | Re-solve vector port modes and all required independent incident channels | **Planned:** polarization-resolved \(S,T\) and unwanted guided conversion |
| Material absorption | Device | Loss model must be frozen; lossless/lossy comparison **planned** | Produces absorbed power distinct from radiation and insertion loss | Repeat all port/driven solves and the cross-term volume-loss integrations | **Planned:** Hermitian \(Q_{\rm abs}\), absorption for coherent inputs, complex \(S,T\), insertion loss and power ledger |
| Source input port and incident channel | Photon/source | Port number and mode label must be frozen; all computational inputs **planned** | Selects a column or coherent combination of columns of \(S\) | Reuse accepted \(S\) for an already solved channel/frequency | **Planned:** complex output vector, desired and nuisance-channel powers |
| Complex input vector and relative phase | Photon/source | Full normalized vector must be frozen; amplitude/phase cases **planned** | Tests coherent two-input interference and gate action | Multiply accepted \(S\) by the new vector and coherently recombine stored fields or evaluate the exported loss quadratic forms | **Planned:** output amplitudes/phases, \(P_{\rm rad}(\mathbf a)\), \(P_{\rm abs}(\mathbf a)\), passivity/ledger residuals, single-photon transfer data, detection amplitude |
| Input polarization | Photon/source | Vector polarization/channel decomposition must be frozen; selective/mixing cases **planned** | Selects computational and possible nuisance polarization channels | Reuse \(S\) if those channels were solved; otherwise solve each missing independent incident channel | **Planned:** polarization-resolved outputs and conversion |
| Source spectrum and bandwidth | Photon/source | Complex normalized envelope and relative spectral phase must be frozen; narrow/broadband cases **planned** | Weights frequency-dependent scattering into an output photon | Reuse accepted \(S(\omega)\); solve additional frequencies if its grid does not cover the source | **Planned:** \(\mathbf f_{\rm out}(\omega)\), output wavepacket and space-time detection amplitude |
| Port reference planes | Numerical/interface convention | Every plane must be frozen and shown; de-embedding rule **planned** | Fixes propagation phase assigned to each complex matrix element | Re-project or de-embed all excitations consistently; re-solve if planes enter nonuniform regions | **Planned:** reference-plane-tagged complex \(S,T\) and phase checks |
| Port mode ordering, propagation direction, phase and power normalization | Numerical/interface convention | Complete ordered channel list and conventions must be frozen; validation **planned** | Makes matrix indices, amplitudes, reciprocity, and power physically interpretable | Recompute port bases/projections, mutual power metrics or whitening transforms, and every affected matrix and quadratic-form entry | **Planned:** normalized modes, \(W_{\rm in},W_{\rm out}\) or whitening data, complex \(S,T\), \(Q_{\rm rad}\), \(Q_{\rm abs}\), metric-appropriate reciprocity and normalization residuals |
| Mesh, interface refinement, domain, and PML | Numerical | Convergence sequence and PML profile must be frozen; study **planned** | Controls driven fields, open-boundary radiation, and geometric accuracy | Repeat port modes, every independent driven solve, and all cross-term flux/loss integrals with the physical device fixed | **Planned:** convergence of \(S,Q_{\rm rad},Q_{\rm abs}\), fields, passivity, reciprocity, and numerical residual |
| Frequency sampling/interpolation | Numerical | Sampling refinement and interpolation rule must be frozen; study **planned** | Controls bandwidth, derivatives, delay, and wavepacket reconstruction | Solve all port/channel problems at added frequencies and reconstruct the spectrum | **Planned:** converged complex spectra, bandwidth, group delay and space-time amplitude |
| Linear-solver and power-ledger tolerances | Numerical | Solver residual and independent ledger-closure threshold must be declared; study **planned** | Separates numerical nonclosure from physical loss | Repeat driven solves, matrix integrations, metric/whitening, passivity, and reciprocity checks at tighter settings | **Planned:** field residuals, matrix drift, minimum generalized passivity eigenvalue, \(Q_{\rm num}\) norm, metric-appropriate reciprocity residual and ledger closure |

Here \(S(\omega)\) is the full complex scattering matrix over the declared
incident and outgoing port-mode ordering, including every monitored nuisance
guided channel, and \(T(\omega)\) is the declared left-to-right computational
block. Magnitude-only transmission is insufficient: reference-plane phases
and the complex relative output phase are part of the result. Radiation and
absorption that are not represented by discrete port modes remain explicit
terms in the power ledger rather than hidden matrix channels.

**Coherent multi-input loss and matrix gates:** for every incident basis
channel \(j\), either store the complete driven fields
\((\mathbf E^{(j)},\mathbf H^{(j)})\) so they can be coherently recombined, or
export Hermitian radiation and absorption quadratic-form matrices satisfying

\[
P_{\rm rad}(\mathbf a)=\mathbf a^\dagger Q_{\rm rad}\mathbf a,
\qquad
P_{\rm abs}(\mathbf a)=\mathbf a^\dagger Q_{\rm abs}\mathbf a.
\]

Using the declared outward radiation-flux surface \(\Sigma_{\rm rad}\) and
loss-material volume \(V_{\rm loss}\), form their entries from the cross terms
of the basis fields. For the \(e^{-i\omega t}\) convention, one explicit
Hermitian construction is

\[
(Q_{\rm rad})_{ij}=\frac14\int_{\Sigma_{\rm rad}}
\left[
(\mathbf E^{(j)}\!\times\!\mathbf H^{(i)*})\!\cdot\!\hat{\mathbf n}
+
\left((\mathbf E^{(i)}\!\times\!\mathbf H^{(j)*})
\!\cdot\!\hat{\mathbf n}\right)^*
\right]dA,
\]

For tensor materials, define the dissipative Hermitian imaginary part

\[
\operatorname{Im}_H A:=\frac{A-A^\dagger}{2i}.
\]

This reduces to the ordinary imaginary part for a scalar material and avoids
the ambiguity of entrywise \(\operatorname{Im}\) for anisotropic or
nonreciprocal tensors. Then

\[
(Q_{\rm abs})_{ij}=\frac{\omega}{2}\int_{V_{\rm loss}}
\left[
\mathbf E^{(i)*}\!\cdot\!\operatorname{Im}_H\boldsymbol\epsilon\,
\mathbf E^{(j)}
+\mathbf H^{(i)*}\!\cdot\!\operatorname{Im}_H\boldsymbol\mu\,
\mathbf H^{(j)}
\right]dV,
\]

with the solver's units and material convention recorded. A solver-specific
equivalent is acceptable only when its surface, volume, signs, and
Hermitianization are exported. For passive material degrees of freedom,
require the dissipative operators and the assembled \(Q_{\rm abs}\) to be
positive semidefinite within the declared numerical tolerance. Summing
single-input radiation or absorption
powers is insufficient because it discards relative-phase cross terms.

For complete, mutually power-orthonormal incoming and outgoing bases of a
passive device (or bases whitened to that form), require

\[
I-S^\dagger S\succeq0.
\]

Normalizing each port mode individually is not sufficient when the retained
coefficient basis is nonorthogonal. In an unwhitened basis, export the
Hermitian input/output power metrics \(W_{\rm in}\) and \(W_{\rm out}\) and
instead require

\[
W_{\rm in}-S^\dagger W_{\rm out}S\succeq0.
\]

Equivalently, export and apply a declared whitening transform before using the
identity-metric formula.

When \(Q_{\rm rad}\) and \(Q_{\rm abs}\) account for every nondiscrete
physical channel, define

\[
Q_{\rm num}:=I-S^\dagger S-Q_{\rm rad}-Q_{\rm abs}
\]

in the whitened basis. In an unwhitened basis use

\[
Q_{\rm num}:=W_{\rm in}-S^\dagger W_{\rm out}S
-Q_{\rm rad}-Q_{\rm abs}.
\]

Require \(Q_{\rm num}\) to converge to zero within the declared ledger
tolerance. Add a positive-semidefinite \(Q\) term for every other explicit
environmental channel before assigning the remainder to \(Q_{\rm num}\).
Report the minimum generalized/passivity eigenvalue and the declared norm of
\(Q_{\rm num}\), not only single-column power balances.

For reciprocal materials in consistently ordered, mutually power-orthonormal
reciprocal port bases and reference planes, report the reciprocity residual

\[
\frac{\|S-S^T\|_F}{\|S\|_F}.
\]

For nonorthogonal or biorthogonal coefficient bases, either whiten to such a
reciprocal basis before evaluating this residual or export the solver's
documented metric-weighted reciprocity relation and residual.

State when this symmetry is not expected, for example for an explicitly
nonreciprocal or time-modulated device. The passive-matrix gate is likewise
inapplicable to a declared active-gain device; neither exception may be used
to excuse inconsistent port bases or reference planes.

**Controlled cases:** 50:50; complete transfer only where physically
achievable; detuned; narrowband and broadband; polarization-selective and
polarization-mixing; lossless and lossy; and fabrication-perturbed.

**Required outputs:** the full complex \(S(\omega)\); the forward
computational block \(T(\omega)\); splitting ratio and complex relative output
phase; insertion loss under a declared desired-output definition; reflection;
unwanted guided conversion; radiation; absorption; signed numerical residual;
bandwidth; group delay where relevant; internal fields for every required
independent drive (or sufficient recombination data); Hermitian
\(Q_{\rm rad}\) and \(Q_{\rm abs}\); \(W_{\rm in},W_{\rm out}\) or the
declared whitening transforms; the generalized passivity minimum eigenvalue;
\(Q_{\rm num}\) and its norm; the metric-appropriate reciprocity residual when applicable;
complex output-photon amplitudes; and the output and in-device space-time
detection amplitudes. Each loss channel must be reported separately: insertion
loss is a derived deficit for the declared desired outputs and must not replace
the reflection, unwanted-guided, radiation, absorption, and numerical-residual
ledger entries.

**Function/gate criterion:** accept a beam-splitter or gate operating point
only if thresholds are declared and frozen before the study for the complex
target matrix under the documented port convention (allowing only the
declared global phase), splitting ratio, relative phase, insertion loss,
reflection and radiation, operating bandwidth, power-ledger closure, and
fabrication/material sensitivity. The accepted point must satisfy every
threshold after port, mesh, domain, PML, frequency, and solver convergence;
the coherent-input quadratic-form ledger, passivity gate, and applicable
reciprocity residual must also converge. No isolated field pattern, single
transmission magnitude, or sum of single-input loss powers is sufficient.

**Implementation status:** the port/scattering equations and required-figure
specification above are documented. No executable 2B artifact, frozen finite
geometry, solved port set, or driven-field data is present, so every complex
matrix, numerical metric, field, power ledger, sweep, tolerance map,
wavepacket, and accepted beam-splitter/gate point listed in this stage is
**planned**.

<details>
<summary>Complete Experiment 2B parameter-study procedure</summary>

1. Freeze and tag the accepted 2A platform, complete finite geometry,
   frequency/material models, source state, port reference planes and channel
   conventions, and all numerical and ledger tolerances.
2. Converge every port mode used as a computational or monitored nuisance
   channel, checking ordering, direction, phase, mutual power metric or
   whitening, normalization, and reference plane before driven solves.
3. Converge the driven fields under mesh, interface, domain, PML, frequency,
   and linear-solver refinement with the physical baseline held fixed.
4. At each frequency, excite every independent incident computational and
   monitored nuisance channel required for the declared full \(S\); project
   every outgoing guided channel and retain complex amplitudes and phases.
   Store every basis driven field or the complete cross-term data needed to
   export Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\).
5. Integrate the declared outward radiation surface and material-loss volume
   including cross terms between every basis-field pair. Close the matrix
   ledger with \(I-S^\dagger S\succeq0\) only for a mutually
   power-orthonormal/whitened passive complete basis, or with
   \(W_{\rm in}-S^\dagger W_{\rm out}S\succeq0\) otherwise. Converge the
   matching \(Q_{\rm num}\) after adding every explicit environmental-channel
   matrix. Evaluate the plain or metric-weighted reciprocity residual required
   by the declared basis. Do not force nonclosure into a physical loss category.
6. Sweep one device parameter at a time, followed by gap--length,
   mismatch--length, and wavelength--geometry maps under frozen remaining
   controls.
7. Reuse the accepted \(S(\omega)\), stored basis fields or loss quadratic
   forms for source-only input vectors and spectra on its solved grid, so
   coherent radiation and absorption cross terms retain relative phase;
   repeat the electromagnetic solves for any new device, frequency, or
   missing incident channel.
8. Compute the frequency-dependent target-matrix error, split, relative phase,
   insertion loss, channel ledger, bandwidth and group delay, then reconstruct
   output-photon wavepackets and in-device/output detection amplitudes from
   complex data.
9. Apply fabrication and material perturbations, repeat the required solves,
   and test every predeclared operating and ledger threshold on the resulting
   tolerance curves.
10. Export geometry-, convention-, frequency-, excitation-, and
    tolerance-tagged port modes, complex \(S,T\), internal basis fields or
    recombination data, \(Q_{\rm rad}\), \(Q_{\rm abs}\), \(Q_{\rm num}\),
    passivity and reciprocity residuals, photon amplitudes, metrics, and
    figures, marking every uncomputed result as planned.

</details>

## 2.3 Chapter 2 completion gate

- [ ] Isolated-guide modes agree with Chapter 1.
- [ ] Even/odd supermodes and \(\Delta\beta\) converge.
- [ ] Beating agrees with the finite driven-device result where coupled-mode
  theory is valid.
- [ ] Reference planes and port phase conventions are documented.
- [ ] Complex \(S\) and \(T\) matrices are exported.
- [ ] 50:50 power, relative phase, insertion loss, and bandwidth are reported
  separately.
- [ ] The power ledger closes within a declared numerical tolerance.
- [ ] Every coherent incident vector can reuse stored basis driven fields or
  Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\) matrices, with all relative-
  phase cross terms retained.
- [ ] For a passive complete basis, mutually power-orthonormal/whitened
  coordinates satisfy \(I-S^\dagger S\succeq0\); otherwise the exported
  metrics satisfy \(W_{\rm in}-S^\dagger W_{\rm out}S\succeq0\). The matching
  \(Q_{\rm num}\) converges to zero after every explicit environmental-channel
  matrix is included.
- [ ] Reciprocal devices report \(\|S-S^T\|_F/\|S\|_F\) in consistently
  ordered mutually power-orthonormal reciprocal port bases, or a documented
  metric-weighted residual in nonorthogonal/biorthogonal bases; a physical
  reason is recorded when reciprocity symmetry is not expected.
- [ ] Accepted, versioned 2A and 2B baseline files are frozen before any
  comparison or sweep.
- [ ] Every parameter has a value or range, unit, fixed controls, and a device,
  photon/source, or numerical class.
- [ ] Symmetric and detuned cases are explicitly labelled; detuned models
  define \(\kappa\) independently rather than inferring it from the symmetric
  supermode splitting formula.
- [ ] Frequency-grid, port ordering/direction, reference-plane, phase, and
  normalization conventions are frozen and exported.
- [ ] Every device/material or evaluated-frequency change recalculates all
  required port modes and independent incident-channel excitations.
- [ ] A source-only vector or spectrum reuses complex \(S(\omega)\) only on its
  accepted channel and frequency grid.
- [ ] Complex output matrices, amplitudes, separate loss channels, and signed
  numerical residuals are tagged with solver and ledger tolerances.

# Chapter 3 — New beam-splitter structures

## 3.1 Research rule

Compare every proposed structure with the accepted finite 2B directional-
coupler baseline using the same physical platform, ports and reference planes,
source, wavelength/frequency grid, normalization, loss definitions, and
numerical convergence rules. A new field pattern alone is not evidence of
improved beam-splitter function.

## 3.2 Per-design five-stage experiment template

### Stage 1 — Present the complete equation and conditions

Define

\[
\varepsilon(\mathbf r;\mathbf p)
\]

with a finite, interpretable parameter vector. Depending on the design this
may contain a gap function \(g(z)\), width and height functions
\(w_i(z),h_i(z)\), bend/taper control points, finite topology variables,
material regions, or symmetry-breaking parameters. No design vector is
supplied or implied here: every active parameter and bound must be declared in
the versioned design file before a solve. Every design must connect to the
unchanged accepted 2B port sections. Declare the driven Maxwell equation,
material interfaces, port reference planes, outer boundaries, source
convention, and loss model exactly as required by the common protocol and the
2B baseline.

### Stage 2 — Solve the port modes and driven fields

For a longitudinally nonuniform splitter, do not assign one global
\(\beta_m\). Use:

- port eigenmodes and \(\beta_m\) in the uniform leads, with the accepted 2B
  ordering, direction, phase, and power normalization;
- driven full-device fields \(\mathbf E^{(j)}(\mathbf r,\omega)\) and
  \(\mathbf H^{(j)}(\mathbf r,\omega)\) for every required independent
  incident channel;
- the full complex scattering matrix \(S(\omega;\mathbf p)\) and declared
  computational transmission block \(T(\omega;\mathbf p)\).

Project every monitored outgoing channel with complex amplitude retained, and
keep reflection, unwanted guided conversion, radiation, absorption, and the
signed numerical residual as separate ledger terms.

As in 2B, retain every independent basis driven field for coherent
recombination or export the Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\)
matrices formed from all radiation-flux and material-loss cross terms. The
full-basis solve must also provide the power metrics/whitening data, the
corresponding passive-matrix gate, and, when applicable, the plain or
metric-weighted reciprocity residual; single-input loss powers are not
sufficient for a relative-phase source vector.

### Stage 3 — Define the photon and calculate its amplitudes

Apply the same declared input source family used for the accepted 2B baseline:

\[
\mathbf f_{\rm out}(\omega)
=S(\omega;\mathbf p)\mathbf f_{\rm in}(\omega).
\]

Inside the device, reconstruct the wavepacket from the driven fields:

\[
\boldsymbol\psi(\mathbf r,t)
=\sum_j\int d\omega\,
f_j^{\rm in}(\omega)
\mathbf E^{(j)}(\mathbf r,\omega)e^{-i\omega t},
\]

with the solver and photon normalization factors restored consistently. Keep
the complex source vector, relative phase, polarization, and spectral phase so
that both channel amplitudes and the space-time detection amplitude can be
reconstructed.

Reconstruct the magnetic field from the same coherent basis-field
coefficients, or evaluate the inherited \(Q_{\rm rad}\) and \(Q_{\rm abs}\)
forms, before assigning physical loss. A sum of single-input loss powers does
not represent a coherent relative-phase input.

### Stage 4 — Generate the required pictures

- the parameter-tagged geometry with all material boundaries, port planes,
  bends, tapers, and control points visible;
- geometry-overlaid magnitude and phase-sensitive pictures of every required
  internal complex electric and magnetic field;
- accepted input/output port modes and complex projection checks;
- magnitude and phase pictures of the full \(S(\omega)\) and \(T(\omega)\);
- photon channel-amplitude spectra and space-time detection-amplitude pictures;
- convergence, separated loss-ledger, bandwidth, and tolerance pictures.

Use identical axes, wavelength samples, source state, normalization, and colour
scales for pictures that compare the new structure with the accepted 2B
baseline.

### Stage 5 — Study parameters and determine function

**Design-baseline gate:** before any solve or sweep, create a versioned design
parameter file that identifies and inherits the accepted 2B guide/port
baseline and freezes a finite new-structure vector: every geometry, material,
source, numerical, and optimization-sampling variable, including units,
bounds or fixed values. Missing design values are not invented here, and no
Chapter 3 result is accepted without that file.

Device, photon/source, and numerical parameters remain distinct. Every
device/material or evaluated-frequency change rebuilds the geometry and
material model, solves the port modes when affected, solves every required
independent incident channel, projects every monitored output, and rebuilds
the complex \(S(\omega)\) and \(T(\omega)\). A source-only vector or spectrum
change on the accepted channel and frequency grid reuses \(S(\omega)\) and
multiplies it by the new input vector/spectrum. Numerical changes repeat the
unchanged physical and source case to establish convergence.

Lossy or leaky inherited port modes use the common Stage 2 left/right
reciprocity normalization and sign check; the driven quadratic-form ledger,
not modal coefficient magnitudes alone, assigns physical device loss.

| Parameter | Class | Baseline or sweep | Physical role | Recalculate | Required outputs |
|---|---|---|---|---|---|
| Inherited 2B guide/port platform | Device | Accepted versioned 2B ID and unchanged port sections required; comparison **planned** | Fixes the physical platform and controlled reference | Reproduce the accepted 2B response; for each new design rebuild the device and solve all affected ports and drives | Tagged baseline and design geometries, port modes, full complex \(S,T\), and controlled differences |
| Longitudinal gap function \(g(z)\) | Device | Finite representation, bounds, and fixed controls required; sensitivity/map **planned** | Controls distributed coupling and accumulated relative phase | Rebuild/remesh and solve all ports if affected and every independent incident channel at every frequency | Internal complex fields, \(S,T\), split, phase, loss ledger, bandwidth, sensitivity |
| Width/height functions \(w_i(z),h_i(z)\) | Device | Finite parameterization and bounds required; one-at-a-time study **planned** | Control confinement, local modes, mismatch, and polarization response | Rebuild geometry/material interfaces; solve affected ports and all independent drives | Complex fields and matrices, reflection, guided conversion, radiation, polarization metrics |
| Bend/taper/control points and minimum curvature | Device | Every point and minimum-curvature constraint must be frozen, including declared absence; study **planned** | Specifies the finite path and fabrication/adiabaticity constraints | Rebuild exact curves, remesh locally, and repeat affected port and driven solves | Geometry, curvature checks, fields, \(S,T\), loss channels, tolerance response |
| Symmetry-breaking or detuning variables | Device | Symmetric baseline and bounded asymmetric/detuned cases required; study **planned** | Test imbalance, phase correction, and polarization/channel mixing | Rebuild both paths/materials and solve all incident channels | Complex split/phase, target-matrix error, conversion, loss, bandwidth |
| Added material regions, dispersion, anisotropy, and absorption | Device | Every region and tensor/function must be frozen; lossless/lossy controls **planned** | Change the Maxwell operator, polarization coupling, spectral response, and physical absorption | Rebuild materials at each frequency and repeat all affected port/driven solves and cross-term absorption integrations | Complex fields and \(S,T\), \(Q_{\rm abs}\), polarization response, dispersion, coherent absorption and ledger closure |
| Wavelength/frequency grid | Device-response grid | Inherit the accepted 2B grid for comparison; declared extensions/refinement **planned** | Samples device response and provides support for the photon spectrum | Recompute affected port modes and all independent drives at every new or changed frequency | Complex spectra, split/phase/loss, bandwidth, group delay, photon amplitudes |
| Input port/channel | Photon/source | Inherit the controlled 2B input; channel cases **planned** | Selects a column or coherent set of columns of \(S\) | Reuse accepted \(S\) only if the channel was solved; otherwise solve the missing independent drive | Complex output vector, channel probabilities, phase and separated ledger |
| Complex input vector and relative phase | Photon/source | Normalized finite vector and phase convention required; coherent-input cases **planned** | Tests interference and complex gate action | Multiply accepted \(S\) by the new vector and coherently recombine stored basis fields or evaluate the inherited loss quadratic forms | Complex input/output amplitudes, relative phases, \(P_{\rm rad}(\mathbf a)\), \(P_{\rm abs}(\mathbf a)\), target-matrix action, passivity/ledger residuals, detection amplitude |
| Polarization | Photon/source | Inherit the controlled 2B polarization; preserving/mixing cases **planned** | Selects and tests polarization channels | Reuse accepted \(S\) only for solved channels; otherwise solve each missing polarization drive | Polarization-resolved complex outputs and unwanted conversion |
| Source spectrum/bandwidth | Photon/source | Complex normalized spectrum and relative spectral phase required; narrow/broadband cases **planned** | Weights solved response data to form a photon wavepacket | Reuse accepted \(S(\omega)\) only where its grid covers the spectrum; solve missing frequencies | Spectral photon amplitudes, bandwidth, group delay, output and internal space-time amplitude |
| Mesh and local refinement | Numerical | Frozen order/size and interface/curvature refinement sequence required | Controls geometric and field discretization error | Repeat affected port and all driven solves for the unchanged physical/source case | Matrix/field drift, loss-ledger drift, residual and convergence decision |
| Domain and PML | Numerical | Frozen extents/profile and convergence sequence required | Control open-boundary truncation and radiation estimates | Repeat all affected solves with the physical/source case fixed | Complex-matrix convergence, radiation stability, field decay, ledger closure |
| Port planes, ordering, direction, phase, and normalization | Numerical/interface convention | Inherit accepted 2B conventions; any declared change requires a new controlled record | Makes complex matrix entries and comparisons interpretable | Recompute affected port bases/projections, power metrics or whitening, and consistently de-embed every matrix and quadratic-form entry | Convention-tagged port modes, \(W_{\rm in},W_{\rm out}\) or whitening data, \(S,T,Q_{\rm rad},Q_{\rm abs}\), metric-appropriate reciprocity and normalization checks |
| Frequency sampling | Numerical | Inherit 2B samples; refinement/interpolation rule required | Controls spectral derivatives, bandwidth, delay, and wavepacket reconstruction | Solve all added frequencies and repeat spectral reconstruction | Converged complex spectra, bandwidth, group delay and photon amplitude |
| Solver and ledger tolerance | Numerical | Frozen residual and independent power-closure tolerances; tightening study required | Separates numerical nonclosure from physical loss | Repeat port/driven solves, loss cross terms, metric/whitening, passivity, and reciprocity checks at tighter settings | Field/matrix drift, minimum generalized passivity eigenvalue, \(Q_{\rm num}\) norm, metric-appropriate reciprocity residual, tolerance-tagged ledger |
| Optimization sampling | Numerical | Declared bounded variables, sampling rule, stopping rule, and budget required; optimization optional and **planned** | Ranks candidates without redefining validation | Evaluate samples as declared; candidates require fresh converged Maxwell solves | Tagged samples, objective/constraint values, candidate and validation status |

Every candidate inherits the 2B coherent-input ledger. Store each independent
basis driven field or export Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\)
formed from all pairwise flux-surface and loss-volume cross terms, so that

\[
P_{\rm rad}(\mathbf a)=\mathbf a^\dagger Q_{\rm rad}\mathbf a,
\qquad
P_{\rm abs}(\mathbf a)=\mathbf a^\dagger Q_{\rm abs}\mathbf a.
\]

For a passive device with complete, mutually power-orthonormal or whitened
bases, require \(I-S^\dagger S\succeq0\). Otherwise inherit/export
\(W_{\rm in},W_{\rm out}\) and require
\(W_{\rm in}-S^\dagger W_{\rm out}S\succeq0\). Converge the corresponding
identity- or metric-weighted \(Q_{\rm num}\) to zero within the ledger
tolerance after adding a positive-semidefinite matrix for every other explicit
environmental channel. For reciprocal materials, report
\(\|S-S^T\|_F/\|S\|_F\) only in consistently ordered mutually
power-orthonormal reciprocal port bases/reference planes; otherwise inherit a
declared whitening transform or solver-specific metric-weighted reciprocity
residual. Document the physical nonreciprocal condition when symmetry is not
expected.

**Controlled cases:** accepted 2B baseline; symmetric and asymmetric;
adiabatic; interferometric or resonant if applicable; polarization-preserving
and polarization-mixing; narrowband and broadband; lossless and lossy; and
fabrication-perturbed.

Resonant metrics are not required for a nonresonant design. If a resonant
design is instantiated, declare the loaded, intrinsic, and external quality-
factor definitions \((Q_{\rm L},Q_{\rm i},Q_{\rm e})\) and the extraction
method (for example a linewidth, complex-pole, ring-down, or documented
coupled-mode fit) before reporting any \(Q\) value.

**Required outputs:** parameter-tagged geometry and internal complex fields;
the full complex \(S(\omega)\) and \(T(\omega)\); splitting ratio; relative
phase; complex target-matrix error; insertion loss; reflection; unwanted
guided conversion; radiation; absorption; signed numerical residual;
bandwidth and group delay; complex photon amplitudes and the internal/output
space-time detection amplitude; every stored basis field or coherent-
recombination record; Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\);
\(W_{\rm in},W_{\rm out}\) or whitening transforms; generalized passivity
minimum eigenvalue; \(Q_{\rm num}\) and its norm; applicable plain or
metric-weighted reciprocity residual; convergence histories; and tolerance
distributions.
Also report the singular values and polar decomposition \(T=VP\), plus the
closest conditional unitary \(V\) under the declared port-phase conventions.
All loss channels remain separate.

**Function/gate criterion:** compare the new design with the accepted 2B
baseline under identical platform, ports, source, wavelength grid,
normalization, loss definitions, and convergence controls. Accept it only if
every predeclared complex-gate, splitting, phase, loss, bandwidth, power-ledger,
coherent-input quadratic-form, passivity, applicable reciprocity, and tolerance
threshold passes; improvement in one metric cannot hide degradation in
another. If \(T\simeq\sqrt\eta U\), report the approximately
uniform survival \(\eta\) and unitary \(U\) separately. If the singular values
differ, report mode-dependent loss rather than one ideal gate plus one loss
number.

**Implementation status:** **planned**. All Chapter 3 structures, parameter
studies, fields, complex matrices, photon amplitudes, comparisons, gate
metrics, and numerical results remain planned until a finite design vector and
its converged solver artifacts exist.

<details>
<summary>Complete per-design parameter-study and validation procedure</summary>

1. Freeze and tag the inherited accepted 2B baseline and a finite new-design
   vector containing every new geometry, material, source, numerical, and
   optional optimization variable, bound, unit, and fixed control.
2. Reproduce the accepted 2B baseline solve with its ports, source, frequency
   grid, normalization, loss definitions, coherent-input quadratic forms,
   port power metrics/whitening, passivity/reciprocity gates, and convergence
   criteria unchanged.
3. Perform one-at-a-time sensitivity solves, rebuilding the Maxwell problem
   for each device/frequency change and keeping every undeclared control fixed.
4. Compute selected two-parameter maps only where a named interaction matters.
5. Optionally optimize only declared bounded variables with the frozen sampling
   and stopping rules. Optimizer interpolation and surrogate predictions may
   rank candidates but are not validated Maxwell results.
6. Re-evaluate every selected candidate with fresh, fully converged port modes
   and driven Maxwell solutions for all required independent incident
   channels. Store every basis field or form all pairwise radiation-flux and
   material-loss cross terms needed for \(Q_{\rm rad}\) and \(Q_{\rm abs}\).
7. Evaluate finalists on an independent validation grid that was not used to
   select or optimize the candidates.
8. Apply declared fabrication and material tolerance perturbations and retain
   the full complex matrices, loss quadratic forms, passivity/reciprocity
   metrics/whitening data, residuals, and separate loss ledger for every
   perturbation.
9. Propagate the declared complex input photon vector and spectrum through the
   accepted matrices, coherently recombine stored fields or evaluate the loss
   quadratic forms, and reconstruct channel and space-time amplitudes.
10. Make the controlled 2B comparison against every predeclared gate, split,
    phase, loss, bandwidth, matrix-ledger, metric-aware passivity, reciprocity,
    convergence, and tolerance threshold, then export parameter-, solver-,
    frequency-, excitation-, and tolerance-tagged
    geometry, complex data, figures, and pass/fail status.

</details>

## 3.3 Chapter 3 completion gate

- [ ] A versioned design file identifies the accepted 2B baseline and freezes
  a finite new-design vector with all values/bounds, units, and fixed controls.
- [ ] Every parameter is classified as device, photon/source, or numerical,
  and every recalculation action has been executed.
- [ ] The new structure uses the accepted 2B physical platform, ports,
  conventions, source, wavelength grid, normalization, loss definitions, and
  numerical convergence rules for the controlled comparison.
- [ ] Every required independent incident excitation has a converged driven
  Maxwell solution, and source-only reuse occurs only on accepted \(S\) grids.
- [ ] Complete complex \(S(\omega),T(\omega)\), photon amplitudes, internal
  fields, and separate reflection/conversion/radiation/absorption/residual data
  are available and tolerance-tagged.
- [ ] Coherent source vectors retain radiation and absorption cross terms via
  stored basis fields or Hermitian \(Q_{\rm rad}\) and \(Q_{\rm abs}\), and
  source-only reuse applies these records with the accepted \(S\).
- [ ] Passive complete-basis candidates satisfy
  \(I-S^\dagger S\succeq0\) in mutually power-orthonormal/whitened
  coordinates or \(W_{\rm in}-S^\dagger W_{\rm out}S\succeq0\) otherwise.
  Their matching \(Q_{\rm num}\) converges to zero after all environmental
  channels are included, and reciprocal candidates pass the declared plain or
  metric-weighted residual unless a physical exception is documented.
- [ ] Stage 4 pictures show material boundaries and retain phase without being
  used as stand-alone evidence of function.
- [ ] The complex gate, splitting, phase, loss, bandwidth, ledger, and
  fabrication/material tolerance thresholds all pass on an independent final
  validation grid.
- [ ] Gate function, absolute survival, and any mode-dependent loss are
  reported and compared with 2B without allowing one metric to hide another.
- [ ] Every claim is regenerated from code or a reproducible solver project;
  optimizer interpolation or surrogate output is labelled unvalidated.

# Immediate implementation order

1. Circular scalar LP\(_{01}\) solver and required figures.
2. Slab TE solver reproducing the recorded numerical values.
3. Shared source-projection and photon-amplitude code.
4. Full-vector circular verification.
5. Rectangular full-vector solver workflow.
6. Triangular full-vector solver workflow.
7. One-waveguide comparison table.
8. Uniform two-guide supermode solver.
9. Finite directional-coupler scattering calculation.
10. New-structure parameterization and comparison.

The first implementation milestone is not merely obtaining \(n_{\rm eff}\).
It is one reproducible circular-waveguide run that produces the geometry map,
normalized mode field, complex source overlap, photon occupation amplitude,
and all required boundary and convergence evidence.
