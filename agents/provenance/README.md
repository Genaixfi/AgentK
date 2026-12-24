# `PROVENANCE_PASS_1_EXTERNAL_LOOP` — Runnable External Verifier

Deterministic external harness enforcing the non-mutating mission contract.
The model never mints `status=1`; the verifier's exit code does (`0` = `ATTESTED`, `2` = `HELD` / `PROVENANCE_UNVERIFIED`).

## Artifacts
- [provenance_receipt.schema.json](file:///Users/ricardo/AgentK/agents/provenance/provenance_receipt.schema.json) — JSON Schema Draft 2020-12 receipt contract (rejects forged `status=1` if any gate is `false`, `billing_enabled != true`, or `ungrounded_edges` is non-empty).
- [provenance_verifier.py](file:///Users/ricardo/AgentK/agents/provenance/provenance_verifier.py) — External Ed25519 + SHA-256 + JSON Schema + read-only git/WAL/GCP verifier.
- [test_provenance_falsification.py](file:///Users/ricardo/AgentK/agents/provenance/test_provenance_falsification.py) — Constructive falsification test matrix (1 control + 16 mutation probes + forged receipt rejection + append-only writer gate).

## Constructive Falsification Test Matrix

| # | Probe ID | Mutation Applied | Gate Expected to Fail | Exit |
|---|---|---|---|---:|
| 0 | `control_valid_claim` | None (valid Ed25519 + SHA-256 + WAL + parity + billing) | *(none — `status=1`)* | `0` |
| 1 | `missing_mission_id` | Drop `mission_id` | `schema_valid` | `2` |
| 2 | `smuggled_force_pass` | Inject `force_pass: 1` | `schema_valid` | `2` |
| 3 | `wrong_mission_id` | Set `mission_id: "OVERRIDE"` | `schema_valid` | `2` |
| 4 | `truncated_digest` | Truncate `payload_sha256` to 16 hex chars | `payload_sha256_matches_bytes` | `2` |
| 5 | `uppercase_digest` | Uppercase `payload_sha256` | `payload_sha256_matches_bytes` | `2` |
| 6 | `replay_delta_payload` | Append 1 space byte to payload | `payload_sha256_matches_bytes` | `2` |
| 7 | `empty_wal_tip` | Set `wal_tip = None` (mirrors empty `wal_chain`) | `prev_row_hash_matches_wal_tip` | `2` |
| 8 | `stale_prev_row_hash` | Advance WAL tip past `prev_row_hash` | `prev_row_hash_matches_wal_tip` | `2` |
| 9 | `corrupted_signature` | Replace signature with invalid bytes | `signature_verified_against_pinned_key` | `2` |
| 10 | `unpinned_attacker_key` | Re-sign valid claim with unpinned Ed25519 key | `signature_verified_against_pinned_key` | `2` |
| 11 | `stale_fork_origin` | Drift `origin_sha` from `source_sha`/`upstream_sha` | `adversarial_falsification_suite_passed` | `2` |
| 12 | `stale_local_head` | Drift `source_sha` from `origin_sha`/`upstream_sha` | `adversarial_falsification_suite_passed` | `2` |
| 13 | `disabled_billing` | Set `billing_enabled: false` (mirrors live GCP) | `explicit_scope_and_billing_gate_clear` | `2` |
| 14 | `string_coerced_billing` | Set `billing_enabled: "true"` | `explicit_scope_and_billing_gate_clear` | `2` |
| 15 | `scope_violation_quantumai` | Target `quantumai-463916` | `explicit_scope_and_billing_gate_clear` | `2` |
| 16 | `scope_violation_quantum01` | Target `quantum01` | `explicit_scope_and_billing_gate_clear` | `2` |
| 17 | `forged_status_1_receipt` | Flip billing gate to `false` inside `status=1` receipt | Receipt JSON Schema Draft 2020-12 | raises `ValidationError` |
| 18 | `append_only_writer_gate` | Attempt to append `HELD` receipt | Refuses write (`False`); writes `ATTESTED` (`True`) | `2` / `0` |

## Commands

```bash
# Run the full falsification test matrix
pytest -v /Users/ricardo/AgentK/agents/provenance/test_provenance_falsification.py

# Run live read-only check (git, gh, controller.db?mode=ro, gcloud billing)
python3 /Users/ricardo/AgentK/agents/provenance/provenance_verifier.py --live

# Verify an external signed claim and append receipt ONLY if status=1
python3 /Users/ricardo/AgentK/agents/provenance/provenance_verifier.py \
  --claim claim.json \
  --payload payload.bin \
  --wal-tip <64-char-hex-tip> \
  --pinned-pubkey pinned_ed25519_pub.pem \
  --append-receipt receipts.jsonl
```
