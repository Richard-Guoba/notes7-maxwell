# SDD ledger — plan: notes/07_photon_modes_waveguides_and_loss/experiments/docs/2026-08-16-experiments-1b-1c-1d-2a-implementation-plan.md

Baseline: no Git repository; verification checkpoints and filesystem review packages replace commits and Git diffs.
Baseline verification: 2026-08-16 — `python -m unittest discover -s notes/07_photon_modes_waveguides_and_loss -p test_*.py` — 26 tests passed.
Task 1: in progress
Task 1: review — spec issues; Important: domain_width/domain_height missing from positive-dimension validation and negative tests.
Task 1: minor (deferred): task-1-report lists test_environment_structure.py as changed, but the initial review package omitted that out-of-brief compatibility diff.
Task 1: fix round 1/5 in progress
Task 1: fix round 1/5 (1 addressed, 0 open — domain dimensions now validated and behaviorally tested; filesystem fix snapshot reviewed)
Task 1: minor (deferred): fix report's GREEN subsection labels focused evidence but does not repeat the focused command verbatim.
Task 1: complete (pre-task/current filesystem review package; review clean after fix round 1; controller verification 31 tests passed)
Task 2: in progress
Task 2: review — spec issues; Important: mesh bounds echoed instead of measured; normalization trusted cached power metadata; reparse guard missed non-symlink/non-junction reparse tags.
Task 2: minor (deferred): bow-tie self-intersection test is rejected by the exact-three-vertex gate before Shapely validity.
Task 2: minor (deferred): reserved core name `cladding` can be overwritten by the domain material.
Task 2: fix round 1/5 in progress
Task 2: fix round 1/5 (3 addressed, 0 open — measured mesh bounds, independently recomputed power, and generic reparse-tag guard; filesystem fix snapshot reviewed)
Task 2: minor (deferred): geometry RED stopped at missing-helper import, so it did not separately demonstrate the generic-reparse assertion failing before implementation; scoped review deemed evidence adequate.
Task 2: complete (added-file and fix-only review packages; review clean after fix round 1; controller verification 51 tests passed)
Task 3: in progress
Task 3: minor (deferred): ModeSolveError docstring names only eigensolver failures although the same exception represents an undefined exact-zero phase reference.
Task 3: complete (added-file filesystem review package; spec and quality approved; controller verification 54 tests passed)
Task 4: in progress
Task 4: review — spec issue; Important: symmetric_transfer omitted required delta and Omega outputs.
Task 4: minor (deferred): test asserts localized Gram/deviation but does not assert exported raw global_gram.
Task 4: minor (deferred): exact synthetic transfer checkpoint shares a setUpClass that performs a real FEM solve instead of being fully independent.
Task 4: fix round 1/5 in progress
Task 4: fix round 1/5 (1 addressed, 0 open — delta and nonnegative Omega exported and tested for both beta orders; fixture-only stability change reviewed)
Task 4: minor (deferred): accepted tracking fixture now uses .81, so exact .80 boundary acceptance lacks a direct regression while production retains >=.80.
Task 4: complete (added-file and fix-only review packages; review clean after fix round 1; controller verification 60 tests passed)
Task 5: in progress
Task 5: concurrent external change — root notes.md hash changed during implementation; preserved without restore or edit; notes_experiment.md and 1A hashes remained stable.
Task 5: review — Critical: one-shot backup restoration could leave target incomplete after transient failure; Important: schema_version accepted bool/float equality with integer 1.
Task 5: minor (deferred): plotting helper closes figures only after successful save instead of in finally.
Task 5: fix round 1/5 in progress
Task 5: fix round 1/5 (2 addressed, 0 open — bounded failed-name restoration and exact integer schema version; fix-only review clean)
Task 5: complete (added-file and fix-only review packages; controller verification 90 tests passed; concurrent notes.md preserved)
Task 6: in progress
Task 6: review — Important: root bracketing skipped representable modes arbitrarily near cutoff; production spectrum used the frozen relative sigma with an incorrect half-width/exponent convention.
Task 6: fix round 1/5 in progress
Task 6: fix round 1/5 (2 original findings addressed; 1 new Important open — high-order cutoff-adjacent float rounding can emit raw characteristic residual above requested tolerance)
Task 6: fix round 2/5 in progress
Task 6: fix round 2/5 (residual contract addressed; 1 Important open — single-ULP-above-cutoff branch silently continued when no interior binary64 u exists; review package omitted driver-test diff)
Task 6: fix round 3/5 in progress
Task 6: fix round 3/5 (single-ULP silent omission replaced by branch-labelled RootRepresentationError; prior evidence gap closed; no open Critical/Important findings)
Task 6: complete (added-file plus three scoped fix review packages; controller verification 110 tests passed; real assets README-only; baseline planned)
Task 7: in progress
Task 7: review — Important: source ledger retained only quasi-TE modes and omitted a real bound quasi-TM channel; order-sensitivity gate compared order-2 medium with order-1 fine; unsupported non-baseline physics/geometry inputs were silently ignored.
Task 7: minor (deferred): common-basis projection accuracy/self-power is not recorded or independently gated.
Task 7: minor (deferred): `bulk_mesh_size_um` is a requested value, not an independently enforced realized core control, so its metadata name may overstate enforcement.
Task 7: fix round 1/5 in progress
Task 7: fix round 1/5 (all-bound source basis and equal-scale order comparison addressed; one Important remained — count fields were coerced, allowing fractional/integral-float/numeric-string values to reach work or truncate)
Task 7: fix round 2/5 in progress
Task 7: fix round 2/5 (exact built-in-int frozen count preflight added; internal four-mode test override kept separate; no open Critical/Important findings)
Task 7: complete (added-file plus two scoped fix review packages; independent review approved; controller verification 119 tests passed; real assets README-only; baseline planned)
Task 8: in progress
Task 8: shared compatibility defect — rounded Gmsh 4.1 reread failed in meshio; explicit validated Gmsh 2.2 opt-in added for 1D only with default 4.1 behavior preserved.
Task 8: review — Important: raw modal fields/Poynting used inconsistent units; projected tracking overlap was unnormalized; bulk mesh size was not applied; external preflight was incomplete; production rebuilt the zero carrier.
Task 8: minor (deferred): semantic validator status vocabulary and propagation-loss key scan are narrow.
Task 8: minor (deferred): final MSH regression does not directly assert published artifact physical tags.
Task 8: fix round 1/5 in progress
Task 8: fix round 1/5 (units/Poynting, normalized projected overlap plus retained-power quality, distinct bulk/interface refinement, broad preflight, and zero-carrier reuse addressed; one Important remained — expected external contract circularly reread runtime baseline file)
Task 8: minor (deferred): spectral tracking serializes eight unlabeled entries beside nine aligned carrier arrays.
Task 8: minor (deferred): requested bulk/cladding sizes are not hard realized edge maxima and terminology could imply otherwise.
Task 8: fix round 2/5 in progress
Task 8: fix round 2/5 (complete immutable in-code external contract added; canonical self-alias mutations rejected pre-work; no open Critical/Important findings)
Task 8: complete (added-file, shared-defect, and two scoped fix review packages; independent review approved; controller verification 137 tests passed; real assets README-only; baseline planned)
Task 9: in progress
Task 9: review — Important: fixed Hadamard localization forced zero detuning/full transfer for width mismatch; basis/evolution gates were algebraic identities; rebuilt sweeps did not enforce all localized gates.
Task 9: minor (deferred): Gram-aware/raw projected matrices are described as exported but omitted from JSON/NPZ.
Task 9: minor (deferred): peak-transfer length remains finite for exactly zero coupling with nonzero detuning.
Task 9: fix round 1/5 in progress
Task 9: review amendment — direct isolated-target reconstruction `<1e-3` is mathematically impossible because target-span capture is ~0.986 and isolated targets overlap; replaced with symmetric Löwdin localization, full FEM weak-form residual, and independent reduced evolution without weakening approved gates.
Task 9: fix round 1/5 (measured non-Hadamard detuning, Löwdin covariance, FEM two-state residual, distinct full/reduced propagation, and all per-point gates/rollback addressed; no open Critical/Important findings)
Task 9: minor (deferred): localized gate decision label reads global Gram deviation while the actual localized Gram is separately hard-rejected, causing an evidence/serialization mismatch.
Task 9: minor (deferred): symmetric K2 averaging assumes the implemented ±1 physical phase gauge and is not covariant under arbitrary external complex target rephasing.
Task 9: complete (added-file plus amended fix review package; independent review approved; controller verification 153 tests passed; real assets README-only; baseline planned)
Task 10: in progress
Task 10: production blocker — approved direct `run_1b.py` command failed before numerical work because the `experiments` package was absent from direct-script import path; no publication/status/doc change.
Task 6: production-entry fix — direct-file bootstrap added with real subprocess test; review found one Important shadow-package precedence path.
Task 6: production-entry fix round 1 (validated Notes root normalized/deduplicated/promoted to sys.path[0]; shadow-first regression and independent review clean; controller verification 156 tests passed)
Task 6: minor (deferred): shallow unexpected direct-file ancestry can raise incidental `IndexError` rather than labelled `RuntimeError`.
Task 6: minor (deferred): package-marker reparse behavior lacks a dedicated regression.
Task 10: 1B production accepted (exact eight artifacts; 23/23 decisions; status transitioned to implemented only after independent validation).
Task 10: production blocker — 1C direct script had the same missing `experiments` import path; 1C remained planned/README-only.
Task 7: production-entry fix (clean/shadow direct CLI and real temp profile regressions; independent review clean; controller focused verification 12/12 passed; canonical six known transient Task10 1B-transition failures deferred until accepted-state tests replace planned scaffolds)
Task 10: 1C production accepted (exact nine artifacts; 7/7 decisions; status transitioned to implemented only after independent validation).
Task 10: production blocker — 1D direct script had the same missing `experiments` import path; 1D remained planned/README-only.
Task 8: production-entry fix (clean/shadow direct CLI and real temp profile regressions; independent review clean; controller focused verification 17/17 passed; canonical ten known transient Task10 1B/1C-transition failures deferred until accepted-state tests replace planned scaffolds)
Task 10: 1D production accepted (exact nine artifacts; 7/7 decisions; status transitioned to implemented only after independent validation; corner pointwise convergence remains explicitly not claimed).
Task 10: production blocker — 2A direct script had the same missing `experiments` import path; 2A remained planned/README-only.
Task 9: production-entry fix (clean/shadow direct CLI and real temp profile regressions; independent review clean; controller focused verification 19/19 passed; canonical transient Task10 1B/1C/1D accepted-state failures deferred until accepted-state tests replace planned scaffolds)
Task 10: 2A production accepted (exact nine generated artifacts plus preserved README; all common/specialized/per-point localized gates; detuned sweeps report no full transfer; status transitioned to implemented only after independent validation).
Task 10: accepted-artifact RED numerical checks passed with exactly four planned-language README failures; documentation/structural accepted-state edits then made accepted tests 3/3 and structure 14/14 green.
Task 10: post-acceptance blocker — 1D/2A immutable contracts encoded top-level `planned` and rejected valid `implemented` reproduction; no scientific gate failure.
Task 8: post-acceptance status-contract fix (planned|implemented handled separately; every other immutable field remains exact; independent review clean; controller focused verification 19/19 passed).
Task 9: post-acceptance status-contract fix (planned|implemented separated; canonical JSON enforces numeric type exactness after review-found Python equality gap; independent review clean; controller focused verification 20/20 passed).
Task 10: review — Important: accepted tests under-enforced grids/tracking/closure/carrier/mapping consistency; README Stage 1 equations/conventions and 1C coefficient were incomplete; 2A notes used the wrong localized-basis sign; report status/chronology/prefreeze evidence was misleading/incomplete.
Task 10: minor (fixed with overlapping disclosure work): snapshot manifest opening overstated contemporaneous capture despite two later reconstructed hash-verified test copies.
Task 10: fix round 1/5 (scientific mutation coverage, exact grids/mappings/JSON↔NPZ, README equations/conventions/coefficients, artifact-derived 2A sign, report chronology/status, and snapshot disclosures addressed; independent review approved with no open Critical/Important findings).
Task 10: minor (historical limitation): 1B pre-freeze asset README SHA-256 was never recorded; only its 178-byte size and current hash can be verified.
Task 10: complete (four accepted/implemented production inventories; documentation and accepted-state tests; independent review approved; controller verification 173 tests passed in 558.829s; protected notes.md/1A unchanged; residue zero).
Task 11: in progress
Task 11: review — no Critical finding; Important: accepted 1C mixed raw FEM modal E/H with SI source arrays while claiming SI units; Important: 1C/1D/2A convergence publications omitted required order and/or localized-gate series; Minor: Task 10 header retained obsolete historical handoff language.
Task 11: fix round 1/5 in progress
Task 11: fix round 1/5 (1C modal E/H converted at the publication boundary to V/m and A/m with independently derived (V/m)^2 intensity and W/um^2 Poynting; 1C/1D order series and 2A order/localized series published; 2A reviewer correction truthfully labels max ||Δa||_2 and plots max(even, odd) order drift; Task 10 checkpoint/table qualified as historical/superseded; all owner reviews approved with no open scoped finding).
Task 11: controller Fix Round 1 verification (accepted/structure/baseline/docs 22/22; shared accepted pycompile exit 0; all 24 PNGs decoded; five required changed figures manually reopened; protected notes.md/1A unchanged; residue zero).
Task 11: Fix Round 1 re-review — APPROVED by the original Task 11 reviewer with no Critical, Important, or Minor findings.
Task 11: complete (fresh unfiltered canonical 183/183 in 279.768s, wrapper 280.98s, exit 0; count increased from 173 by ten new behavioral regressions; exact accepted inventories 9/10/10/10; protected notes.md/1A unchanged; residue zero).
