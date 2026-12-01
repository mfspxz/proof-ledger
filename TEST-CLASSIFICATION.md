# TEST CLASSIFICATION — proof-ledger (R-7 rollout, 2026-10-10)

Tags: **PROPERTY** = security invariant stated without implementation
terms (expectation rewrite needs adversarial sign-off).
**CHANGE-DETECTION** = pins current behavior; update freely.
**MIXED** = invariant + mechanism pin in one test.

No tests were rewritten this round: the envelope/bundle/durability
tests already assert invariants (`*_rejected`, `*_detected`,
`*_fails`) without label-string coupling. One stale-header note below.

## projection_tests.py (11)

| test | class |
|---|---|
| test_replay_deterministic | PROPERTY (replay determinism) |
| test_patch_ops_are_valid_rfc6902 | PROPERTY (all emitted ops are valid RFC 6902) |
| test_claim_lifecycle | CHANGE-DETECTION (derivation behavior pin) |
| test_stub_for_orphan_assertion | PROPERTY (orphan assertion stubs, never lost) |
| test_late_claim_preserves_stub_evidence | PROPERTY (late claim merges, never clobbers) |
| test_malformed_record_isolated | PROPERTY (one bad record never kills replay) |
| test_pointer_escaping | PROPERTY (RFC 6901 escaping conformance) |
| test_real_ledger_shape | CHANGE-DETECTION (shape pin; expectations derived from the ledger itself, not hardcoded) |
| test_check_current_stale_missing | PROPERTY (staleness detection invariant) |
| test_cli_check_exit_codes | CHANGE-DETECTION (CLI exit-code matrix pin) |
| test_no_torn_reads | PROPERTY (atomic rename: readers never see torn docs) |

## organelles/test_organelles.py (5)

| test | class |
|---|---|
| test_manifests_ok | PROPERTY (schema validity + Write/ExternalEffect ops carry granted capabilities) |
| test_dispatch_cov | PROPERTY (every contracted op is dispatchable) |
| test_exec_json_ok | CHANGE-DETECTION (execution.json shape pin) |
| test_adapter_smoke | CHANGE-DETECTION (wire-format smoke) |
| test_no_secrets | PROPERTY (no secret-shaped material in manifests) |

## rs/tests/cli_flags.rs (3) -- all CHANGE-DETECTION

t010_1_force_full_rebuilds, t010_2_no_full_fallback_refuses,
t010_3_bad_flag_value_is_usage_error.

## rs/tests/durability.rs (12)

| test | class |
|---|---|
| concurrent_writers_no_lost_updates | PROPERTY |
| concurrent_processes_append_atomically | PROPERTY |
| crash_during_append_is_detected_and_repaired | PROPERTY |
| repair_refuses_midfile_corruption | PROPERTY (fail-closed repair) |
| repair_refuses_broken_prefix_chain | PROPERTY (fail-closed repair) |
| strict_parse_rejects_invalid_schema_and_nonobjects | PROPERTY |
| duplicate_claim_identity_fails_fold | PROPERTY (identity uniqueness) |
| semantic_audit_catches_lifecycle_violations | PROPERTY |
| semantic_audit_catches_stale_verification | PROPERTY |
| envelope_interop_with_known_vector | CHANGE-DETECTION (known-answer vector) |
| bundle_verify_rejects_reordered_records | PROPERTY |
| audit_determinism_same_ledger_same_mode | PROPERTY |

## rs/tests/envelope_vectors.rs (4)

| test | class |
|---|---|
| vectors_byte_identical_or_pinned_divergent | CHANGE-DETECTION (vector pin) |
| negative_vectors_rejected_by_both | PROPERTY |
| chain_vectors_link_under_rust | CHANGE-DETECTION (vector pin) |
| timestamp_offset_hashes_as_written | CHANGE-DETECTION (hash behavior pin) |

## rs/tests/projection.rs (5)

| test | class |
|---|---|
| t009_1_fixture_differential | CHANGE-DETECTION (differential vs Python) |
| t009_2_real_ledger_differential | CHANGE-DETECTION (differential vs Python) |
| t009_3_no_torn_reads | PROPERTY |
| t009_4_check_exit_code_matrix | CHANGE-DETECTION |
| t009_5_error_paths | MIXED (error-path behavior pins + fail-closed invariants) |

## rs/tests/projection_incremental.rs (13)

| test | class |
|---|---|
| t010_1_differential_0_50 / _50_1 / _50_1000 / _50_0_noop | CHANGE-DETECTION (x4, differential pins) |
| t010_2_rotated_ledger_loud_fallback | PROPERTY (fallback is loud, never silent) |
| t010_2_no_full_fallback_refuses | PROPERTY (fail-closed without full-replay) |
| t010_3_noop_mtime_unchanged | CHANGE-DETECTION |
| t010_3_cli_noop_reports_current | CHANGE-DETECTION |
| t010_4_kill_mid_replay_keeps_old_projection | PROPERTY (crash safety) |
| t010_5_perf_100k_1k | CHANGE-DETECTION (perf pin) |
| t010_6_check_behind_by | CHANGE-DETECTION |
| t010_7_dump_patches_tail_only | CHANGE-DETECTION |
| t010_8_missing_projection_is_full_replay | PROPERTY (correctness fallback) |

## rs/tests/rt_spree.rs (4) -- all PROPERTY (adversarial invariants)

rt_sweep_001_chain_rewriteable, rt_env_forgery_without_key,
rt_fuzz_envelope_verifier, rt_hmac_key_not_leaked_in_errors.

Note: the file header says "Spree artifact (not committed)" -- it IS
present in the working tree at classification time. If it is meant to
stay uncommitted, that is a hygiene question for the repo owner, not a
classification question.

## rs/src unit tests (51)

- time.rs (4): parse_rejects = PROPERTY; epoch_zero, known_date,
  parse_roundtrip = CHANGE-DETECTION (known-answer pins).
- canon.rs (5): floats_rejected, u64_beyond_i64_rejected, hash_stable =
  PROPERTY; keys_sorted_no_whitespace, i64_boundaries_accepted =
  CHANGE-DETECTION (format pins).
- probe.rs (8): file_probe_hash_match_and_mismatch,
  contract_probe_match_and_mismatch = MIXED (tamper-detection invariant
  + exact match semantics); the other 6 = CHANGE-DETECTION (probe
  behavior pins).
- envelope.rs (16): wrap_verify_roundtrip, chain_links =
  CHANGE-DETECTION; the other 14 (sig_covers_seal_chain,
  forged_*/missing_*/wrong_*/tampered_*/bad_status/invisible_*/chain_break/malformed_prev_hash)
  = PROPERTY.
- bundle.rs (6): bundle_lied_record_count_rejected,
  bundle_hash_stable_over_record_order_of_keys, bundle_tamper_detected,
  bundle_status_lie_detected = PROPERTY; bundle_roundtrip,
  bundle_unknown_claim = CHANGE-DETECTION.
- projection.rs (9): pointer_escape_round_trip, derive_ops_pure,
  stub_for_orphan_assertion, replay_isolates_malformed_records,
  replay_late_claim_preserves_stub_evidence = PROPERTY;
  apply_patch_add_replace_remove, truthiness_matches_python_guards,
  replay_sets_meta, wasm32_honest_fail_message = CHANGE-DETECTION.
- organelle.rs (3): static_manifest_validates,
  rust_manifest_matches_static_json = CHANGE-DETECTION;
  registers_and_runs_full_lifecycle_with_receipts = MIXED.

## Totals

108 tests: **59 PROPERTY / 45 CHANGE-DETECTION / 4 MIXED.**
No rewrites, no expectation changes this round. The envelope.rs unit
suite (14/16 PROPERTY) and durability.rs (11/12 PROPERTY) are the
model citizens.
