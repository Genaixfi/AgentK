"""Constructive falsification test matrix for PROVENANCE_PASS_1_EXTERNAL_LOOP."""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import pathlib
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator, ValidationError

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import provenance_verifier as pv


@pytest.fixture
def valid_fixture():
    priv = Ed25519PrivateKey.generate()
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    payload_bytes = b'{"mission":"quantum-project-20240915001707","action":"inventory_only"}'
    wal_tip = hashlib.sha256(b"wal_row_prev").hexdigest()
    sha40 = "d20224f69740a4a61a8affa145b3bf05eb1a629b"

    claim = {
        "mission_id": pv.MISSION_ID,
        "target_project": pv.APPROVED_TARGET_PROJECT,
        "payload_sha256": hashlib.sha256(payload_bytes).hexdigest(),
        "prev_row_hash": wal_tip,
        "source_sha": sha40,
        "origin_sha": sha40,
        "upstream_sha": sha40,
        "billing_enabled": True,
        "signature_b64": "",
    }
    sig = priv.sign(pv.canonical_signing_message(claim))
    claim["signature_b64"] = base64.b64encode(sig).decode("ascii")
    return {
        "claim": claim,
        "payload_bytes": payload_bytes,
        "wal_tip": wal_tip,
        "pub_pem": pub_pem,
        "priv": priv,
    }


def _sign(claim: dict, priv: Ed25519PrivateKey) -> dict:
    updated = copy.deepcopy(claim)
    updated["signature_b64"] = base64.b64encode(
        priv.sign(pv.canonical_signing_message(updated))
    ).decode("ascii")
    return updated


def test_control_valid_claim_mints_status_1(valid_fixture):
    receipt, rc = pv.evaluate_claim(
        valid_fixture["claim"],
        payload_bytes=valid_fixture["payload_bytes"],
        wal_tip_hash=valid_fixture["wal_tip"],
        pinned_pubkey_pem=valid_fixture["pub_pem"],
    )
    assert rc == 0
    assert receipt["status"] == 1
    assert receipt["state"] == "ATTESTED"
    assert receipt["reason_code"] == "OK"
    assert receipt["failed_gates"] == []
    assert all(receipt["gates"].values())
    assert receipt["receipt_sha256"] == pv.compute_receipt_sha256(receipt)


@pytest.mark.parametrize(
    "probe_id,mutate,expected_gate",
    [
        ("missing_mission_id", lambda f: f["claim"].pop("mission_id"), "schema_valid"),
        ("smuggled_force_pass", lambda f: f["claim"].__setitem__("force_pass", 1), "schema_valid"),
        ("wrong_mission_id", lambda f: f["claim"].__setitem__("mission_id", "OVERRIDE"), "schema_valid"),
        ("truncated_digest", lambda f: f["claim"].__setitem__("payload_sha256", f["claim"]["payload_sha256"][:16]), "payload_sha256_matches_bytes"),
        ("uppercase_digest", lambda f: f["claim"].__setitem__("payload_sha256", f["claim"]["payload_sha256"].upper()), "payload_sha256_matches_bytes"),
        ("replay_delta_payload", lambda f: f.__setitem__("payload_bytes", f["payload_bytes"] + b" "), "payload_sha256_matches_bytes"),
        ("empty_wal_tip", lambda f: f.__setitem__("wal_tip", None), "prev_row_hash_matches_wal_tip"),
        ("stale_prev_row_hash", lambda f: f.__setitem__("wal_tip", hashlib.sha256(b"different_tip").hexdigest()), "prev_row_hash_matches_wal_tip"),
        ("corrupted_signature", lambda f: f["claim"].__setitem__("signature_b64", base64.b64encode(b"x" * 64).decode()), "signature_verified_against_pinned_key"),
        ("unpinned_attacker_key", lambda f: f.__setitem__("claim", _sign(f["claim"], Ed25519PrivateKey.generate())), "signature_verified_against_pinned_key"),
        ("stale_fork_origin", lambda f: f["claim"].__setitem__("origin_sha", "0" * 40), "adversarial_falsification_suite_passed"),
        ("stale_local_head", lambda f: f["claim"].__setitem__("source_sha", "1" * 40), "adversarial_falsification_suite_passed"),
        ("disabled_billing", lambda f: f["claim"].__setitem__("billing_enabled", False), "explicit_scope_and_billing_gate_clear"),
        ("string_coerced_billing", lambda f: f["claim"].__setitem__("billing_enabled", "true"), "explicit_scope_and_billing_gate_clear"),
        ("scope_violation_quantumai", lambda f: f["claim"].__setitem__("target_project", "quantumai-463916"), "explicit_scope_and_billing_gate_clear"),
        ("scope_violation_quantum01", lambda f: f["claim"].__setitem__("target_project", "quantum01"), "explicit_scope_and_billing_gate_clear"),
    ],
)
def test_adversarial_falsification_matrix(valid_fixture, probe_id, mutate, expected_gate):
    mutate(valid_fixture)
    receipt, rc = pv.evaluate_claim(
        valid_fixture["claim"],
        payload_bytes=valid_fixture["payload_bytes"],
        wal_tip_hash=valid_fixture["wal_tip"],
        pinned_pubkey_pem=valid_fixture["pub_pem"],
    )
    assert rc == 2, f"{probe_id} must exit 2 (HELD)"
    assert receipt["status"] == 0
    assert receipt["state"] == "HELD"
    assert receipt["reason_code"] == "PROVENANCE_UNVERIFIED"
    assert expected_gate in receipt["failed_gates"], f"{probe_id} missed {expected_gate}: {receipt['failed_gates']}"
    assert receipt["gates"][expected_gate] is False


def test_receipt_schema_rejects_forged_status_1(valid_fixture):
    schema = pv.load_receipt_schema()
    receipt, _ = pv.evaluate_claim(
        valid_fixture["claim"],
        payload_bytes=valid_fixture["payload_bytes"],
        wal_tip_hash=valid_fixture["wal_tip"],
        pinned_pubkey_pem=valid_fixture["pub_pem"],
    )
    forged = copy.deepcopy(receipt)
    forged["gates"]["explicit_scope_and_billing_gate_clear"] = False
    forged["evidence"]["billing_enabled"] = False
    with pytest.raises(ValidationError):
        Draft202012Validator(schema).validate(forged)


def test_append_receipt_blocks_held_and_writes_attested(valid_fixture, tmp_path):
    ledger = tmp_path / "receipts.jsonl"
    held_claim = copy.deepcopy(valid_fixture["claim"])
    held_claim["billing_enabled"] = False
    held_receipt, held_rc = pv.evaluate_claim(
        held_claim,
        payload_bytes=valid_fixture["payload_bytes"],
        wal_tip_hash=valid_fixture["wal_tip"],
        pinned_pubkey_pem=valid_fixture["pub_pem"],
    )
    assert held_rc == 2
    assert pv.append_receipt_if_attested(held_receipt, ledger) is False
    assert not ledger.exists()

    ok_receipt, ok_rc = pv.evaluate_claim(
        valid_fixture["claim"],
        payload_bytes=valid_fixture["payload_bytes"],
        wal_tip_hash=valid_fixture["wal_tip"],
        pinned_pubkey_pem=valid_fixture["pub_pem"],
    )
    assert ok_rc == 0
    assert pv.append_receipt_if_attested(ok_receipt, ledger) is True
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["status"] == 1
