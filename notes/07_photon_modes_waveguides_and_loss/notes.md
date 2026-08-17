# Photon Modes, Waveguides, and Loss

This note follows one photon from preparation through a Maxwell mode basis and a waveguide, and distinguishes ideal guided propagation from amplitude transferred to unmonitored channels.

## 1. One photon, one wavepacket, many coordinates

![Maxwell modes, photon occupation amplitudes, and the resulting spacetime detection amplitude](assets/photon-state-three-objects.svg)

The three columns name different objects, not three competing accounts. One photon, one complete wavepacket mode, and a superposition in a chosen Maxwell basis are compatible descriptions: the basis resolves the same excitation into the available field patterns and their complex occupation amplitudes.

\[
|\Psi\rangle
=\sum_m\int d\omega\,f_m(\omega)\hat a_m^\dagger(\omega)|0\rangle,
\qquad\
\sum_m\int d\omega\,|f_m(\omega)|^2=1,
\]

Here \(f_m(\omega)\) is a complex probability amplitude for the Maxwell channel labelled by \(m,\omega\); the normalization says that the one-photon excitation has total probability one over this complete basis.

\[
\boldsymbol\psi(\mathbf r,t)
=\langle0|\hat{\mathbf E}^{(+)}(\mathbf r,t)|\Psi\rangle
=\sum_m\int d\omega\,\mathcal E_m f_m\mathbf e_m
e^{i\beta_mz-i\omega t}.
\]

\(\boldsymbol\psi\) is a spacetime photodetection amplitude, rather than an ordinary universal photon-position wavefunction. Under a declared ideal detector response and normalization, its squared magnitude can describe a detection pattern.

![Complex spectral and modal weights forming a finite one-photon wavepacket](assets/spectral-to-spacetime-wavepacket.svg)

A finite wavepacket needs both the magnitude and phase of the spectral amplitude: its transverse profile, spectral/modal weights, and propagation phase together set the spacetime detection amplitude.

## 2. What Maxwell's equations make available

![Complete Maxwell mode space: available channels and selected occupied amplitudes](assets/complete-maxwell-mode-space.svg)

For a longitudinally uniform section, the available field patterns solve

\[
\nabla\times\mu^{-1}\nabla\times\mathbf E
=\omega^2\varepsilon\mathbf E,
\qquad
\mathbf E_m(\mathbf r;\omega)
=\mathbf e_m(x,y;\omega)e^{i\beta_m(\omega)z}.
\]

The transverse profile \(\mathbf e_m=(e_{m,x},e_{m,y},e_{m,z})^T\) is a complex vector field profile. A waveguide supplies a small set of discrete bound modes while radiation and other electromagnetic channels still exist. The complete Maxwell basis contains electromagnetic solutions: forward and backward guided modes, radiation/substrate modes, and polarization or higher-order modes.

Environment or material degrees of freedom enter an enlarged Maxwell-plus-environment loss description; they are not Maxwell eigenmodes. Availability does not imply occupation, either within the Maxwell subset or in the enlarged description.

## 3. What determines photon occupation

![Projection of an incoming transverse field onto the waveguide's complete output channels](assets/entrance-mode-projection.svg)

At a labelled transverse reference plane, the prepared one-photon state has modal occupation amplitude

\[
f_m(\omega)=\langle0|\hat a_m(\omega)|\Psi\rangle,
\]

where \(m\) labels a Maxwell channel and \(\omega\) labels frequency.  The occupation is set by the field presented to the entrance, not merely by which modes the guide makes available.  In a simplified orthonormal teaching convention, its spatial and polarization overlap with guided mode \(m\) is

\[
c_m(\omega)
=\int_A\mathbf e_m^*(x,y;\omega)\cdot
\mathbf E_{\rm in}(x,y;\omega)\,dA,
\qquad
f_m(\omega)=c_m(\omega)f_{\rm source}(\omega).
\]

Here \(\mathbf E_{\rm in}\) is the incoming transverse field at that plane, \(c_m\) is the corresponding overlap coefficient, and \(f_{\rm source}\) is the source spectral amplitude before this modal selection. Both \(c_m(\omega)\) and \(f_{\rm source}(\omega)\) are generally complex amplitudes. Modal and frequency probabilities require the relevant mode normalization and frequency integration or summation; \(|c_m|^2\) alone is not universally normalized. This teaching convention may require both \(\mathbf E\) and \(\mathbf H\), with power or scattering normalization, in a full-vector formulation.

Source emission, spectral amplitude, polarization, spatial profile, alignment, interface geometry, a taper or grating, filters, and preceding optics can all control occupation.  Filtering is therefore one occupation control: it can reshape the spectral or spatial-polarization content delivered to the entrance, but it is not the definition of occupation.  Amplitude that does not enter the target guided mode is still assigned to other orthogonal output channels rather than treated as a destroyed photon.

## 4. Direct preparation and external preparation

![Three preparation routes meeting one entrance plane and branching into complete output channels](assets/preparation-routes.svg)

After the interface, a useful channel accounting is

\[
|\Psi_{\rm out}\rangle
=|\Psi_{\rm guided}\rangle
+|\Psi_{\rm radiation}\rangle
+|\Psi_{\rm reflected}\rangle.
\]

This displayed three-branch decomposition is a nonabsorbing, lossless-interface optical-channel model. Each branch is generally itself a sum or integral over orthogonal modes: the guided branch can include desired and other guided modes, while radiation and reflected branches include their respective continua or discrete channels. Retaining all three preserves a complete normalized optical output in that model.

For a general absorbing interface or structure, the enlarged description adds an environment/material-output branch alongside the three optical branches. The photon is then transferred to that branch rather than destroyed; the optical subset alone is no longer complete.

**Direct preparation.** An emitter placed and oriented to couple to a guided target can prepare it directly; its position, dipole polarization, spectrum, and local photonic environment set the achieved overlap.

**Previous-guide or fibre preparation.** A photon already travelling in a fibre or prior waveguide can be delivered through a mode converter or interface, whose geometry and alignment determine scattering into the new guide's desired, unwanted, radiation, and backward channels.

**Free-space preparation.** A free-space wavepacket can be focused onto a coupler or interface; focusing, wavefront, polarization, and registration with the entrance profile set its overlap, so near-unit overlap is a design target rather than an automatic guarantee.

## 5. One waveguide with one or several guided modes

![One material waveguide supporting two individually confined bound modes](assets/one-guide-two-modes.svg)

A single material core can support several discrete bound Maxwell modes.  The
fundamental mode can have one main intensity maximum, whereas a higher-order
mode can have several intensity maxima separated by a signed-field node.
**Each bound mode is individually confined.**  The cladding tail is part of
each mode's own spatial field profile; adding modes is not what creates
confinement.

For two occupied guided modes in a uniform section, the detection amplitude is

\[
\boldsymbol\psi(x,y,z)
=c_0\mathbf e_0(x,y)e^{i\beta_0z}
+c_1\mathbf e_1(x,y)e^{i\beta_1z},
\]

where \(c_0\) and \(c_1\) are complex occupation amplitudes, \(\mathbf e_0\)
and \(\mathbf e_1\) are transverse vector field profiles, and \(\beta_0\) and
\(\beta_1\) are their propagation constants.  This is a coherent field
amplitude, not a sum of probabilities.  Its local intensity-like detection
pattern expands as

\[
\begin{aligned}
|\boldsymbol\psi|^2
={}&|c_0|^2|\mathbf e_0|^2
+|c_1|^2|\mathbf e_1|^2\\
&+2\operatorname{Re}\!\left[
c_0c_1^*\mathbf e_0\cdot\mathbf e_1^*
e^{i(\beta_0-\beta_1)z}
\right].
\end{aligned}
\]

![Four aligned views of the two individual modal intensities, their signed cross correction, and the combined detection pattern](assets/two-mode-interference.svg)

The first two panels are nonnegative single-mode contributions.  The third is
a signed, pointwise interference correction: it is **not a third mode** and
not a third spatial block.  Its sign and magnitude vary with the relative
phase, so it can shift or reshape the local high-detection-amplitude region
inside and near the guide.  Field sign must not be confused with intensity:
the intensity panels remain nonnegative even when a field profile has opposite
signed lobes.

The relative phase repeats on the beat length

\[
L_{\rm beat}=\frac{2\pi}{|\beta_1-\beta_0|}.
\]

In an ideal uniform lossless guide, these statements hold separately:

- total guided probability: constant in the ideal uniform lossless section;
- local transverse detection pattern: can change with \(z\);
- probability inside the material core alone: can change with \(z\).

The last statement does not imply loss: probability can redistribute between
the material core and the evanescent portions of the still-guided modal field,
while the complete guided-subspace probability remains constant.

## 6. Two close waveguides form one Maxwell system

![Even and odd global eigenmodes of the complete two-core Maxwell system](assets/two-guide-supermodes.svg)

Two close cores, their cladding/vacuum gap, and the surrounding cladding are
one permittivity distribution and therefore one Maxwell eigenproblem—not two
independent guides with an extra interaction added afterward.  For identical,
closely spaced guides, the two guided propagation eigenmodes are approximately

\[
\mathbf e_+\simeq\frac{\mathbf u_a+\mathbf u_b}{\sqrt2},
\qquad
\mathbf e_-\simeq\frac{\mathbf u_a-\mathbf u_b}{\sqrt2},
\]

with the inverse relations

\[
\mathbf u_a\simeq\frac{\mathbf e_++\mathbf e_-}{\sqrt2},
\qquad
\mathbf u_b\simeq\frac{\mathbf e_+-\mathbf e_-}{\sqrt2}.
\]

Here \(\mathbf e_+\) and \(\mathbf e_-\) are global even and odd signed
fields across both cores.  Each normally has one intensity maximum in each
core; the weak evanescent amplitude is continuous through the gap.  The two
material-core centres are geometric material locations, while the intensity centroid of either symmetric intensity pattern lies on the symmetry plane.  It
is not a field maximum or an intensity maximum.  For the odd signed field, the
symmetry plane is instead a field node.

## 7. Eigenbasis, localized basis, and easy propagation

![The propagation eigenbasis and localized basis are unitary coordinates on the same guided subspace](assets/eigenbasis-localized-basis.svg)

The localized fields \(\{\mathbf u_a,\mathbf u_b\}\) are a useful path-like
basis for the same two-dimensional guided subspace.  For the displayed
\(1/\sqrt2\) formulas to be a unitary change of coordinates, both this basis
and the propagation eigenbasis \(\{\mathbf e_+,\mathbf e_-\}\) are
**orthonormal under the declared inner product**.  An arbitrary statement
\(\mathbf E=\mathbf g_1+\mathbf g_2\) does not by itself define a modal
basis: the proposed fields must be valid, linearly independent fields with a
declared inner product and normalization.  A valid nonorthogonal basis can
still span the subspace, but its coordinate transformation is generally not
unitary and requires the corresponding dual-basis or Gram-matrix treatment.

![Relative eigenmode phase produces interference in the localized basis](assets/two-guide-beating.svg)

The eigenbasis diagonalizes the uniform propagation operator, so its complex
amplitudes only acquire phase:

\[
c_\pm(z)=c_\pm(0)e^{i\beta_\pm z}.
\]

An initially localized \(\mathbf u_a\) excitation contains equal \(+\) and
\(-\) eigenmode amplitudes.  Their relative phase changes the interference in
the localized coordinates, giving (for the normalized ideal two-mode model)

\[
P_a(z)=\cos^2\!\left(\frac{\Delta\beta z}{2}\right),
\qquad
P_b(z)=\sin^2\!\left(\frac{\Delta\beta z}{2}\right),
\qquad
\Delta\beta=\beta_+-\beta_-.
\]

Thus a localized-basis amplitude can mix even in a perfectly uniform device:
it is interference between eigenmode phases, not a basis change causing
physical eigenmode coupling.  The physical field is basis-independent.
Genuine eigenmode coupling requires a perturbation or longitudinal change to
the structure; merely rewriting the same field in another basis does not.

## 8. Guided tails and genuinely unguided occupation

![A guided mode's evanescent cladding tail contrasted with occupation of an orthogonal radiation mode](assets/guided-tail-versus-radiation.svg)

For a photon conditioned on occupying a particular bound guided mode, that
mode's transverse Maxwell profile extends through the core and its evanescent
cladding tail.  The tail is therefore part of the spatial profile of the
**same guided mode**; it is not a separate radiation-mode occupation and does
not add a second probability channel merely because it lies outside the core.

By contrast, a state with radiation (or other unguided) amplitudes occupies
different orthogonal Maxwell modes.  With radiation-mode amplitudes
\(f_r(\omega)\), their probability bookkeeping is, for the stated
normalization,

\[
P_{\rm nonguided}
=\sum_r\int d\omega\,|f_r(\omega)|^2.
\]

Thus \(P_{\rm nonguided}\) sums or integrates squared magnitudes of
coefficients belonging to different orthogonal modes.  It is not the amount
of one guided mode that happens to be in cladding.  A particular preparation
can have both a guided coefficient and orthogonal radiation coefficients; the
field patterns then describe distinct occupied channels.

## 9. Loss as transfer to other channels

![A loss-channel ledger separating physical transfer from post-selection](assets/loss-channel-ledger.svg)

Choose a monitored forward guided-port set and track its amplitude operators.
Two related formulas are useful, but their auxiliary matrices have different
directions and must not be identified.

**Environment-input / Heisenberg-output convention.**  With canonical signal
and environment input operators, the monitored output operators can be written

\[
\hat{\mathbf a}_{\rm out}
=T\hat{\mathbf a}_{\rm in}+K\hat{\mathbf e}_{\rm in},
\qquad
TT^\dagger+KK^\dagger=I_{\rm out}.
\]

Here \(K\) injects the complementary environment *inputs* into the monitored
outputs.  The displayed row relation preserves the monitored output
commutators when the channel operators and normalization are adequate; it is
not a statement that arbitrary phenomenological \(T\) and \(K\) obey this
identity.

**Signal-input amplitude-routing convention.**  If instead we retain only the
part of all output amplitudes generated by the signal input, the monitored and
loss outputs stack as

\[
\begin{bmatrix}
\hat{\mathbf a}_{\rm monitored,out}\\
\hat{\mathbf a}_{\rm loss,out}
\end{bmatrix}_{\!\text{from signal input}}
=
\begin{bmatrix}T\\L\end{bmatrix}
\hat{\mathbf a}_{\rm in},
\qquad
T^\dagger T+L^\dagger L=I_{\rm in}.
\]

This column relation is an input-probability isometry when the monitored and
loss output channels adequately complete the signal's possible destinations.
Here \(L\) maps the signal input into loss *output* channels; it is not the
environment-input injection matrix \(K\) in the first convention.  The two
identities therefore express different orientations of a consistent enlarged
scattering description.

For one monitored mode, the Heisenberg pure-loss relation is

\[
\hat a_{\rm out}
=\sqrt\eta e^{i\phi}\hat a_{\rm in}
+\sqrt{1-\eta}\hat e_{\rm in},
\]

so \(\sqrt\eta e^{i\phi}\) and \(\sqrt{1-\eta}\) are amplitudes; their
squared magnitudes give the corresponding probability weights (for a
normalized one-photon input and the stated vacuum-environment model).  A full
unitary signal-plus-environment transformation also supplies the companion
loss output and fixes the relative phases needed to preserve all
commutators.  In its signal-input column, the monitored and loss amplitudes
have squared magnitudes \(\eta\) and \(1-\eta\), consistently realizing the
second convention without identifying \(L\) with \(K\).

**Interface mismatch and backward reflection.**  A discontinuity can transfer
an incident forward guided amplitude into a backward reflection channel.  It
is physical loss from a monitored *forward* guided-port set, while remaining
an amplitude in the enlarged channel description.

**Radiation and substrate leakage.**  Discontinuities, bends, and roughness
can couple guided amplitude into orthogonal radiation or substrate modes.  The
result is physical loss from the monitored forward set, not a reclassification
of that guided mode's evanescent tail.

**Unwanted guided-mode conversion.**  Amplitude can remain forward and guided
but appear in an unintended guided mode or port.  That is a device failure
when the desired mode alone defines success.  It is loss from the monitored
set only if that unwanted mode or port is excluded from the selected monitored
forward set; if it is included, it is monitored redistribution rather than
loss from that set.

**Material absorption and environment.**  Material absorption transfers
amplitude into material and other environmental degrees of freedom.  It is
physical loss from the monitored forward set, but the photon has not simply
vanished from the complete Maxwell-plus-environment theory.

**Post-selection rejection.**  Rejecting an otherwise surviving propagation
event because it fails a later selection rule is a statement about retained
data, not physical photon loss.  It must be counted separately from transfer
to reflection, radiation, or environment channels.

Accordingly, loss from the monitored forward guided-port set means amplitude
has been transferred to channels outside that set.  The complete enlarged
description retains those channels; only the restricted monitored description
has lost that amplitude.

## 10. Unified picture

![Unified map from geometry and Maxwell modes through preparation, propagation, and loss channels](assets/unified-mode-to-loss-chain.svg)

*Figure 13. The physical stages and their corresponding mathematical objects form one chain from the structure to monitored and unmonitored output channels. The loss-output map (L) is distinct from the environment-input map (K) used in Section 9.*

\[
\boxed{
\begin{aligned}
\text{geometry/materials}
&\rightarrow\text{complete Maxwell modes},\\
\text{source/preparation}
&\rightarrow\text{occupation amplitudes},\\
\text{interfaces}
&\rightarrow\text{projection and scattering},\\
\text{uniform sections}
&\rightarrow e^{i\beta_mz},\\
\text{coherent superposition}
&\rightarrow\text{local interference pattern},\\
\text{environmental coupling}
&\rightarrow\text{loss from monitored modes}.
\end{aligned}}
\]

### After this note, you should be able to answer

- [ ] What is the difference between a photon, its wavepacket, a Maxwell mode, and a detection amplitude?
- [ ] What determines which available modes a prepared photon occupies?
- [ ] What happens when a free-space, fibre, or previous-waveguide photon reaches a new waveguide?
- [ ] Why can a uniform one-waveguide multimode superposition reshape locally while remaining guided?
- [ ] Why do the even and odd eigenmodes of two close guides occupy both cores?
- [ ] Why is eigenmode propagation simple, while a localized basis appears to couple?
- [ ] Why is an arbitrary field split not automatically a modal decomposition?
- [ ] What distinguishes an evanescent guided tail from a radiation-mode component?
- [ ] In what precise sense do reflection, radiation, absorption, and monitored-port loss enter the photon description?
