# Waveguide benchmark matrix

This matrix defines independent targets for qualifying the Maxwell platform. It is
not a claim that results from different dimensional reductions are interchangeable.
Cross-section eigenvalues (`XS-*`) belong to the mode workflow; finite-device
transmission and scattering (`BEND-*`, `DC-*`, `YJ-*`, and `MMI-*`) belong to the
device workflow.

The machine-readable companion is
[`benchmark-data/benchmarks.json`](benchmark-data/benchmarks.json), and BibTeX
records are in [`sources.bib`](sources.bib).

## Evidence policy

- **Reported** means the source prints the value in text, a table, code output, or
  a machine-readable example. No plot reading was used for a reported value.
- **Inferred** means the source describes a relation such as “split evenly”; the
  corresponding numerical test (for example, zero imbalance) is an interpretation
  and is labelled as such.
- **Digitized** would mean a value was read from a plot. No digitized value is used
  as a minimum acceptance target in this matrix.
- **Complete** means the disclosed text/code plus linked source assets determine the
  geometry and simulation inputs. **Incomplete** entries remain useful comparison
  cases, but their missing inputs must be resolved before they become acceptance
  tests.
- Material constants are to be copied as used by the source, even when a modern
  dispersive model would be more physical. A second run with approved platform
  materials is a new study, not a reproduction.

## Minimum benchmark set

| Priority | ID | Family | Why it is the minimum practical benchmark | Reference target | Reproduction status |
|---|---|---|---|---|---|
| P0 | XS-01 | Rectangular cross-section | Small, exact official mode-solver case with printed modal indices and an explicit unphysical-mode warning | At 1.55 µm, `n_eff = 2.3305624` for mode 0 and `1.5458229` for mode 1 | Complete |
| P0 | DC-01 | Directional coupler | Official Meep/GDS example using the same backend family and modal S-parameter extraction planned for the platform | At gap `d = 0.13 µm`, equal through/cross output power (inferred imbalance approximately zero); converged `|S11|² ≈ 10⁻⁶` and `|S21|² ≈ 10⁻⁸` | Complete with the cited GDS asset |
| P1 | BEND-01 | Partial-Euler 90° bend | Primary paper has both numerical method comparison and a fabricated cascade with per-bend loss | For the measured TE-like case, `0.007 dB/bend` at `p = 0.2`, versus `0.028 dB/bend` for the circular case `p = 0` | Physical inputs disclosed; numerical controls and fabricated contour incomplete |
| P1 | YJ-01 | Y-junction | Primary, fabricated, CMOS-compatible splitter with cross-wafer statistics | Mean insertion loss `0.28 ± 0.02 dB`; nominal 50:50 split; coupling ratio reported wavelength-insensitive from 1500–1580 nm | Incomplete: optimized spline ordinates are graphical rather than tabulated |
| P1 | MMI-01 | 1×4 MMI splitter | Fully disclosed polygon construction can be ported to any polygon-capable backend | Optimized `L_MMI = 11.15 µm`, `W_MMI = 4.90 µm`: approximately equal outputs and total excess loss `< 0.2 dB` at 1.55 µm | Complete |

The five rows above satisfy family coverage. P0 cases should be wired first because
they are inexpensive and exercise mode ordering and multiport bookkeeping. P1 cases
then qualify curved paths and splitter physics.

## XS-01 — rectangular silicon cross-section

**Source.** Flexcompute's official Tidy3D 2.0.2 “Mode sources and mode
monitors” example [@flexcompute2025modes].

**Geometry and materials.** Length unit is micrometre. The strip/ridge is
`0.45 µm` wide and `0.22 µm` high, extends along `x`, sits on a semi-infinite
silica substrate, and has air above. The source represents lossless,
dispersionless indices `n_Si = 3.48`, `n_SiO2 = 1.45`, and the default air
background. The cross-section plane spans `3 µm × 2 µm`; the full example
domain is `5 µm × 4 µm × 2 µm` with PML on every side and an automatically
generated grid with at least 20 steps per wavelength.

**Excitation and metric.** Solve the first three modes at `λ0 = 1.55 µm`,
ordered by decreasing real effective index. Compare complex `n_eff`, field
decay at the mode-plane boundary, and TE/TM classification. For a lossless
reproduction, the imaginary part should converge toward zero.

**Directly reported values.** The official output is
`[2.3305624, 1.5458229, 1.3637079]`. The source identifies modes 0 and 1 as
physical guided modes and warns that mode 2 does not decay at the plane
boundary. Therefore, the third number is a negative-control target, not an
accepted guided mode.

**Ambiguities and comparison rule.** The example uses a particular Tidy3D
2.0.2 grid generator and periodic mode-plane boundary assumption; a FEM/PML
mode solver will not reproduce the last digits without a convergence study.
Record mesh, window, boundary condition, mode parity, and mode-overlap matching.
Compare the converged modes by field overlap before comparing their indices.

## DC-01 — Meep GDS directional coupler

**Source.** The official Meep GDS-import tutorial and the version-1.34.0
`coupler.py` and `coupler.gds` assets
[@meep2026coupler; @meep2026couplercode]. This source is the preferred first
finite-device benchmark because it exposes the exact modal
coefficient calculation used to form port transmittance.

**Geometry and materials.** The GDS contains two identical strip-waveguide
polygons with adiabatic tanh tapers and four ports. Treat the cited GDS as part
of the input record; do not redraw it from the documentation image. The example's
shell loop sweeps branch separation `d = 0.02…0.30 µm` in `0.02 µm` increments,
and the documented equal-split case requires an explicit additional run at the
off-grid value `d = 0.13 µm`. Its 3D
variant uses `0.22 µm` silicon, `1.0 µm` oxide, and `0.78 µm` air; the source
uses `ε_Si = 12`, `ε_oxide = 2.25`, `1 µm` PML, and `λ0 = 1.55 µm`. The
minimum run is the documented 2D case at 50 pixels/µm; a later 3D run is a
separate verification.

**Excitation and metric.** Inject band 1 at port 1 with the documented 2D
parity (`EVEN_Y + ODD_Z`). Form `Tj = |aj|²/|a1|²` for ports 2–4. Record the
complex S-parameters as well as `T2`, `T3`, `T4`, reflected/radiated power, and
power balance.

**Directly reported values.** The tutorial states that `d = 0.06 µm` transfers
the input almost completely to port 4, `d = 0.13 µm` splits it evenly between
ports 3 and 4, and `d = 0.30 µm` leaves it in port 3. It also reports
infinite-resolution reflection limits of approximately `|S11|² = 10⁻⁶` and
`|S21|² = 10⁻⁸`.

**Inferred value.** “Split evenly” is converted to the acceptance quantity
`|T3 - T4| ≈ 0` at `d = 0.13 µm`. Do not replace it with `T3 = T4 = 0.5`:
the source explicitly notes radiative loss in the tapers.

**Ambiguities and comparison rule.** The GDS, not prose, is canonical for
widths, taper length, coupling length, and monitor rectangles. Archive its
hash with any reproduction. The reported reflection floor requires a
resolution sweep; the tutorial notes that resolving `|S21|²` needs roughly
150 pixels/µm. Use a straight-waveguide normalization run when comparing small
reflections across implementations.

## BEND-01 — measured partial-Euler bend

**Source.** Vogelbacher et al., “Analysis of silicon nitride partial Euler
waveguide bends” [@vogelbacher2019partial]. The primary paper defines the
partial-Euler construction and its parameter `p`, where `p = 0` is circular
and `p = 1` is pure Euler.

**Geometry and materials.** Keep the paper's generic numerical study and its
fabricated comparison as distinct cases. The numerical setup uses a
`700 nm × 160 nm` SiN cross-section embedded in SiO2, `n_SiN = 2.02`,
`n_SiO2 = 1.46`, and `λ = 850 nm`; absorption, scattering, and substrate leakage
are omitted. Its EME/FDTD cross-check is a TM-like 90° bend with
`R_eff = 40 µm`. The fabricated comparison uses `R_eff = 50 µm`, a measured
width of `680 nm`, nominal SiN thickness of `160 nm`, and ellipsometric values
`n_SiN = 1.92` and `n_SiO2 = 1.46` at the same wavelength. Its test path
contains 240 cascaded bends for TE-like polarization, separated by `10 µm`
straight segments and normalized to a straight reference. The paper's
equations, not a fitted Bézier approximation, define both centerlines.

**Excitation and metric.** Excite the fundamental TE-like mode at 850 nm.
Compute modal transmission after each 90° bend and express the cascade slope
as dB per bend, excluding reference-path coupling and propagation loss in the
same way as the paper.

**Directly reported values.** The circular bend (`p = 0`) loses
`0.028 dB/bend`; the optimized partial-Euler bend at `p = 0.2` loses
`0.007 dB/bend`. The same paper reports that its EME and FDTD calculations for
a `700 nm × 160 nm`, `R_eff = 40 µm`, TM-like 90° bend agree within `0.01 dB`
or `7%`, which is a useful independent numerical cross-check.

**Ambiguities and comparison rule.** The numerical geometry and materials are
disclosed, but the Lumerical mesh, domain, and boundary settings and the full
EME modal-basis/convergence controls are not. The fabricated contour is also
incomplete: sidewall angle, corner rounding, and the actual film thickness at
every die are not completely specified. The authors show that a change from 160
to 158 nm materially changes TM loss. Never use the generic numerical index
`2.02` for the fabricated target, whose measured index is `1.92`. Treat the
TE-like measured value as a process-level minimum benchmark and attach
contour/thickness uncertainty to any simulation comparison. Since `0.007 dB`
is extracted from 240 bends, a single-bend simulation needs enough dynamic
range to resolve a transmission change of about `0.16%`.

## YJ-01 — compact silicon Y-junction

**Source.** Zhang et al., “A compact and low loss Y-junction for submicron
silicon waveguide” [@zhang2013yjunction].

**Geometry and materials.** The device is fabricated on an SOI wafer with a
nominal `220 nm` top-silicon layer using a 248 nm CMOS-compatible process. The
optimized junction/taper footprint is smaller than `1.2 µm × 2 µm`, with a
minimum feature size of `200 nm`. The taper is a spline through 13 optimized
width ordinates (`w1…w13`) shown in the paper.

**Excitation and metric.** Reproduce the symmetric fundamental-mode input and
measure the sum and imbalance of the two output modal powers. Use cascades of
different junction counts, fit loss in dB versus count, and compare the fitted
per-junction slope over 1500–1580 nm. This avoids folding grating-coupler loss
into the device loss.

**Directly reported values.** Cross-wafer mean insertion loss is
`0.28 ± 0.02 dB` per junction. The source reports a nominal 50:50 splitter and
wavelength-insensitive coupling ratio over the `80 nm` band from 1500 to
1580 nm. Its individual example fit gives `0.27 ± 0.01 dB/junction`.

**Known incompleteness.** The optimized `w1…w13` ordinates are presented
graphically rather than as a numeric table, and the exact post-fabrication
contour and wavelength-dependent material models are not supplied as a
machine-readable asset. Do not call a simulation a strict reproduction until
those ordinates are digitized with uncertainty or obtained from the authors.
Until then this is a practical process-level target and an incomplete
geometry-level target. No value digitized from its plots is used here.

## MMI-01 — Si–GaN–Si 1×4 splitter

**Sources.** Flexcompute's versioned official Tidy3D example
[@flexcompute2025mmi], adapted from the open-access primary design of Malka et
al. [@malka2016mmi]. The official notebook is the canonical source for this
specific benchmark because it publishes executable polygon vertices and its
own simulation outputs.

**Geometry and materials.** All lengths are micrometres. Use lossless indices
`n_Si = 3.48`, `n_GaN = 2.305`, and `n_SiO2 = 1.444`. The Si–GaN–Si stack has
two `0.30 µm` Si layers around a `0.10 µm` GaN slot. Access waveguides are
`0.40 µm` wide, taper to `0.80 µm`, and use `2 µm` input and `5 µm` output
tapers. Output gap `g1 = 0.90 µm`. Use the notebook's disclosed 34-vertex
polygon construction and PML/grid settings; do not approximate the tapers.

**Excitation and metric.** Excite the lowest-order input mode at 1.55 µm.
Measure the four output fluxes, modal fractions, pairwise imbalance, and
`excess_loss = -10 log10(sum(T_output))`. The notebook exploits symmetry and
computes the sum as `2(T_inner + T_outer)`.

**Directly reported values.** The initial `L_MMI = 11.20 µm`,
`W_MMI = 5.00 µm` design has about `0.4 dB` excess loss and about `2%`
inner/outer power difference at 1.55 µm. After the documented 3×3 sweep, the
chosen `L_MMI = 11.15 µm`, `W_MMI = 4.90 µm` design has approximately equal
output powers and total excess loss below `0.2 dB` at 1.55 µm. Separately, the
underlying primary paper reports `0.07 dB` insertion loss across the C band;
that number belongs to the paper's optimized FV-BPM design and must not be
substituted for the official notebook result.

**Ambiguities and comparison rule.** The official results are approximate
prose summaries rather than tabulated arrays, and its solver data are not
bundled here. Treat `<0.2 dB` and output equality as the regression targets;
do not invent more digits from the plotted curves. A Meep reproduction must
record whether its material stack and polarization symmetry match the
notebook before attributing disagreement to the solver.

## Integration contract for WP-06

For each benchmark run, store:

1. `benchmark_id` matching this matrix and the JSON companion;
2. exact source asset versions or hashes, including GDS/polygon data;
3. dimensionality, polarization, mode-selection rule, port directions, and
   normalization run;
4. material model, wavelength/frequency, geometry, boundary conditions,
   resolution/mesh, convergence history, and software environment;
5. complex modal amplitudes and S-parameters before derived powers;
6. reported, inferred, and digitized comparisons as separate fields; and
7. deviation from the reference together with numerical and experimental
   uncertainty, without converting a screening run into a qualification claim.

Recommended execution order is `XS-01 → DC-01 → BEND-01 → MMI-01 → YJ-01`.
YJ-01 remains blocked as a strict geometry regression until its spline
ordinates are recovered, but its published cascade loss is usable as an
independent process-level comparison.

## References

Citation keys refer to [`sources.bib`](sources.bib). Stable DOI links are used
for papers; versioned documentation links are used where an official example,
rather than a paper, is the benchmark authority.
