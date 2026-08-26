### Task 5: Execute the two R10 screening rounds

**Files:**
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/preflight/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round1/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round2/**`

**Interfaces:**
- Consumes the committed Task 4 CLI and produces verified immutable Round 1/2 summaries plus either one finalist identity or a screening rejection.

- [ ] **Step 1: Verify the clean producer and prepare complete preflight evidence**

Run `git status --short` and require no output. Choose a new, absent package
directory and the exact new v5 campaign output, both outside every prior root.
Preserve the rejected v4 inputs, including their real raw log, unchanged:

```bash
WP08D_RESULTS=/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler
WP08D_V4_INPUTS="$WP08D_RESULTS/recovery-complete-preflight-v4-inputs"
WP08D_V5_INPUTS="$WP08D_RESULTS/recovery-complete-preflight-v5-inputs"
WP08D_V5_OUTPUT="$WP08D_RESULTS/recovery-complete-preflight-v5"
test -f "$WP08D_V4_INPUTS/focused-tests.raw.log"
test ! -e "$WP08D_V5_INPUTS"
test ! -e "$WP08D_V5_OUTPUT"
```

Run the preparation subcommand once. It launches the following exact pinned
nine-file argv itself, using the current pinned `sys.executable`; it applies
the shown three environment values and writes combined stdout/stderr directly
to `focused-tests.raw.log` before parsing or accepting it:

```text
PYTHONPATH=notes/07_photon_modes_waveguides_and_loss
PYTHONDONTWRITEBYTECODE=1
MPLCONFIGDIR=/tmp/wp08d-preflight-mpl

  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  -m pytest -p no:cacheprovider \
  tests/maxwell_device/test_wp08d_case.py \
  tests/maxwell_device/test_wp08d_four_port.py \
  tests/maxwell_device/test_wp08d_screening.py \
  tests/maxwell_device/test_wp08d_campaign.py \
  tests/maxwell_device/test_wp08b_identity.py \
  tests/maxwell_device/test_wp08b_campaign.py \
  tests/maxwell_device/test_wp08c_campaign.py \
  tests/maxwell_device/test_wp08_power_accounting.py \
  tests/maxwell_device/test_artifacts.py \
  -q
```

The operator command is only:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py prepare-preflight-evidence \
  --output "$WP08D_V5_OUTPUT" \
  --evidence-output "$WP08D_V5_INPUTS"
```

The subcommand derives, rather than accepts, the exact eight named prior roots
under `$WP08D_RESULTS`: original preflight, Round 1, Round 2, original results,
execution history, captured solver output, recovery v2, and recovery v3. It
rejects a missing root or any overlap involving the v5 output or input package.
It must exit zero and create exactly `focused-tests.raw.log`,
`focused-test-record.json`, and `prior-evidence-inventory.json`. Then run
preflight with all three explicit inputs and the same exact v5 output:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py preflight \
  --output "$WP08D_V5_OUTPUT" \
  --focused-test-record "$WP08D_V5_INPUTS/focused-test-record.json" \
  --focused-test-log "$WP08D_V5_INPUTS/focused-tests.raw.log" \
  --prior-evidence-inventory "$WP08D_V5_INPUTS/prior-evidence-inventory.json"
```

Stop if source identity is dirty or changes, the exact argv/environment/files
differ, the pytest summary is neither final nor followed by exactly one
canonical `Elapsed run time = <finite nonnegative decimal> s` Meep footer,
either immediately or after exactly one empty separator line, pytest exits
nonzero, passed is zero, failed/errors/warnings are nonzero, raw-log
bytes/hash/outcome do not agree, the exact prior roots/files/aggregate are
missing or stale, any output overlaps prior evidence, either geometry/reference
audit fails, or the preflight manifest does not cover all three evidence files.

- [ ] **Step 2: Run Round 1 only**

Use the same explicit environment and a `/tmp/wp08d-round1-mpl` cache with subcommand `screen-round1`. Require exactly 15 completed or explicitly failed factor records and a verified campaign manifest. Do not start Round 2 until the Round 1 summary is closed and hashed.

- [ ] **Step 3: Recompute the Round 1 basin decision**

Independently inspect every raw four-port flux, right ledger, audit, and exclusion. If no valid sign-changing bracket exists, write the Round 2 `not_run_no_valid_broad_bracket` record and skip directly to Task 7.

- [ ] **Step 4: Run the one combined final round**

If a basin exists, run `screen-round2` with `/tmp/wp08d-round2-mpl`. Confirm the summary names exactly one Round 1 parent basin, contains no factor outside the combined design, deduplicates Round 1, and reports `solver_invocation_count <= 25`. Infrastructure retries count toward the cap.

- [ ] **Step 5: Freeze one finalist or the screening rejection**

Recompute ordering from raw values. Require exactly one passing finalist fingerprint or none. Do not edit the case or broaden the search after seeing Round 2.
