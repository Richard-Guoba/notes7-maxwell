### Task 5: Execute the two R10 screening rounds

**Files:**
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/preflight/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round1/**`
- Evidence only: `/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler/screen-round2/**`

**Interfaces:**
- Consumes the committed Task 4 CLI and produces verified immutable Round 1/2 summaries plus either one finalist identity or a screening rejection.

- [ ] **Step 1: Verify the clean producer and prepare complete preflight evidence**

Run `git status --short` and require no output. Choose a new, absent package
directory and a durable raw-log path outside every prior root:

```bash
WP08D_RESULTS=/home/guoba/projects/summer-research/maxwell-results/wp08d-directional-coupler
WP08D_PREFLIGHT_INPUTS="$WP08D_RESULTS/recovery-complete-preflight-v4-inputs"
WP08D_RAW_TEST_LOG="$WP08D_RESULTS/recovery-complete-preflight-v4-focused-tests.raw.log"
WP08D_V4_OUTPUT="$WP08D_RESULTS/recovery-complete-preflight-v4"
test ! -e "$WP08D_PREFLIGHT_INPUTS"
test ! -e "$WP08D_RAW_TEST_LOG"
test ! -e "$WP08D_V4_OUTPUT"
```

Run the exact pinned nine-file matrix below. Keep `pipefail` enabled so
`tee` cannot hide pytest failure, capture pytest's own exit code from
`PIPESTATUS[0]`, and stop without preparing or publishing evidence unless it
is zero:

```bash
set -o pipefail
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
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
  -q 2>&1 | tee "$WP08D_RAW_TEST_LOG"
WP08D_TEST_EXIT=${PIPESTATUS[0]}
if [ "$WP08D_TEST_EXIT" -ne 0 ]; then
  echo "WP-08D focused tests failed with exit code $WP08D_TEST_EXIT" >&2
  return "$WP08D_TEST_EXIT" 2>/dev/null || exit "$WP08D_TEST_EXIT"
fi
```

Use the runner's preparation subcommand to source-bind the exact raw log and
generate the canonical aggregate inventory for every prior evidence root.
Each `--prior-root` is a unique canonical `NAME=PATH`; do not include the
new input package or v4 output:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py prepare-preflight-evidence \
  --evidence-output "$WP08D_PREFLIGHT_INPUTS" \
  --raw-test-log "$WP08D_RAW_TEST_LOG" \
  --test-exit-code "$WP08D_TEST_EXIT" \
  --prior-root original-preflight="$WP08D_RESULTS/preflight" \
  --prior-root original-round1="$WP08D_RESULTS/screen-round1" \
  --prior-root original-round2="$WP08D_RESULTS/screen-round2" \
  --prior-root original-results="$WP08D_RESULTS/wp08d-directional-coupler" \
  --prior-root original-executions="$WP08D_RESULTS/execution-history" \
  --prior-root original-captured="$WP08D_RESULTS/captured-solver-output" \
  --prior-root recovery-v2="$WP08D_RESULTS/recovery-native-epsilon-v2" \
  --prior-root recovery-v3="$WP08D_RESULTS/recovery-basin-selector-v3"
```

The subcommand must create exactly `focused-tests.raw.log`,
`focused-test-record.json`, and `prior-evidence-inventory.json`. Then run
preflight with all three explicit inputs:

```bash
env PYTHONPATH=notes/07_photon_modes_waveguides_and_loss PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp/wp08d-preflight-mpl \
  /home/guoba/projects/summer-research/.worktrees/maxwell-solver/.environments/maxwell-device/bin/python \
  scripts/run_wp08d_directional_coupler.py preflight \
  --output "$WP08D_V4_OUTPUT" \
  --focused-test-record "$WP08D_PREFLIGHT_INPUTS/focused-test-record.json" \
  --focused-test-log "$WP08D_PREFLIGHT_INPUTS/focused-tests.raw.log" \
  --prior-evidence-inventory "$WP08D_PREFLIGHT_INPUTS/prior-evidence-inventory.json"
```

Stop if source identity is dirty or mismatched, the exact selected files or
command differ, pytest exit/outcome is not clean, raw-log bytes/hash/outcome do
not agree, any prior root/file/aggregate is stale, either geometry/reference
audit fails, or the preflight manifest does not cover all three evidence
artifacts.

- [ ] **Step 2: Run Round 1 only**

Use the same explicit environment and a `/tmp/wp08d-round1-mpl` cache with subcommand `screen-round1`. Require exactly 15 completed or explicitly failed factor records and a verified campaign manifest. Do not start Round 2 until the Round 1 summary is closed and hashed.

- [ ] **Step 3: Recompute the Round 1 basin decision**

Independently inspect every raw four-port flux, right ledger, audit, and exclusion. If no valid sign-changing bracket exists, write the Round 2 `not_run_no_valid_broad_bracket` record and skip directly to Task 7.

- [ ] **Step 4: Run the one combined final round**

If a basin exists, run `screen-round2` with `/tmp/wp08d-round2-mpl`. Confirm the summary names exactly one Round 1 parent basin, contains no factor outside the combined design, deduplicates Round 1, and reports `solver_invocation_count <= 25`. Infrastructure retries count toward the cap.

- [ ] **Step 5: Freeze one finalist or the screening rejection**

Recompute ordering from raw values. Require exactly one passing finalist fingerprint or none. Do not edit the case or broaden the search after seeing Round 2.
