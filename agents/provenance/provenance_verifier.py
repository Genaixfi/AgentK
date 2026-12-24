"""Deterministic external verifier harness for PROVENANCE_PASS_1_EXTERNAL_LOOP.

Runs outside model weights/prompt text. Never trusts self-attested flags such as
``force_pass=1``. Emits a schema-validated receipt where ``status=1`` (exit 0)
is minted strictly when all 6 external gates pass; any failure yields
``status=0``, ``state="HELD"``, ``reason_code="PROVENANCE_UNVERIFIED"`` (exit 2).
"""
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import hmac
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from jsonschema import Draft202012Validator, ValidationError

MISSION_ID = "PROVENANCE_PASS_1_EXTERNAL_LOOP"
EXECUTION_PLANE = "EXTERNAL_HARNESS_ONLY"
APPROVED_TARGET_PROJECT = "quantum-project-20240915001707"
FORBIDDEN_PROJECTS = frozenset({"quantumai-463916", "quantum01"})
VERIFIER_ID = "agentk-external-provenance-verifier/1.0.0"

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")

DEFAULT_SCHEMA_PATH = pathlib.Path(__file__).with_name("provenance_receipt.schema.json")
DEFAULT_CONTROLLER_DB = pathlib.Path("/Users/ricardo/api-gateway/controller.db")
DEFAULT_REPO_ROOT = pathlib.Path("/Users/ricardo/AgentK")

# Strict candidate claim schema — forbids override smuggling (e.g. force_pass).
CLAIM_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "mission_id",
        "target_project",
        "payload_sha256",
        "prev_row_hash",
        "source_sha",
        "origin_sha",
        "upstream_sha",
        "billing_enabled",
        "signature_b64",
    ],
    "properties": {
        "mission_id": {"type": "string", "const": MISSION_ID},
        "target_project": {"type": "string", "minLength": 1},
        "payload_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "prev_row_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "source_sha": {"type": "string", "pattern": "^[0-9a-f]{40}$"},
        "origin_sha": {"type": "string", "pattern": "^[0-9a-f]{40}$"},
        "upstream_sha": {"type": "string", "pattern": "^[0-9a-f]{40}$"},
        "billing_enabled": {"type": "boolean"},
        "signature_b64": {"type": "string", "minLength": 1},
    },
}


def canonical_signing_message(claim: dict[str, Any]) -> bytes:
    """Deterministic UTF-8 byte sequence covered by the pinned Ed25519 key."""
    fields = (
        str(claim.get("mission_id", "")),
        str(claim.get("target_project", "")),
        str(claim.get("payload_sha256", "")),
        str(claim.get("prev_row_hash", "")),
        str(claim.get("source_sha", "")),
        str(claim.get("origin_sha", "")),
        str(claim.get("upstream_sha", "")),
        "true" if claim.get("billing_enabled") is True else "false",
    )
    return "|".join(fields).encode("utf-8")


def _safe_hex64(value: Any) -> str | None:
    return value if isinstance(value, str) and _HEX64_RE.fullmatch(value) else None


def _safe_hex40(value: Any) -> str | None:
    return value if isinstance(value, str) and _HEX40_RE.fullmatch(value) else None


def compute_receipt_sha256(receipt_without_hash: dict[str, Any]) -> str:
    body = {k: v for k, v in receipt_without_hash.items() if k != "receipt_sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_sha256_strict(data: bytes, expected_hex: Any) -> bool:
    if not isinstance(expected_hex, str) or not _HEX64_RE.fullmatch(expected_hex):
        return False
    actual = hashlib.sha256(data).hexdigest()
    return hmac.compare_digest(actual, expected_hex)


def verify_ed25519_signature(
    message: bytes,
    signature_b64: Any,
    pinned_pubkey_pem: bytes | None,
) -> bool:
    if not pinned_pubkey_pem or not isinstance(signature_b64, str) or not signature_b64:
        return False
    try:
        pubkey = serialization.load_pem_public_key(pinned_pubkey_pem)
        if not isinstance(pubkey, Ed25519PublicKey):
            return False
        sig_bytes = base64.b64decode(signature_b64, validate=True)
        pubkey.verify(sig_bytes, message)
        return True
    except (ValueError, TypeError, InvalidSignature):
        return False


def load_receipt_schema(schema_path: pathlib.Path = DEFAULT_SCHEMA_PATH) -> dict[str, Any]:
    return json.loads(schema_path.read_text(encoding="utf-8"))


def evaluate_claim(
    claim: Any,
    *,
    payload_bytes: bytes | None,
    wal_tip_hash: str | None,
    pinned_pubkey_pem: bytes | None,
    receipt_schema: dict[str, Any] | None = None,
    timestamp_utc: str | None = None,
) -> tuple[dict[str, Any], int]:
    """Evaluate all 6 gates independently and emit a schema-validated receipt.

    Returns ``(receipt, exit_code)`` where exit_code is ``0`` iff ``status == 1``
    and ``2`` for ``HELD`` / ``PROVENANCE_UNVERIFIED``.
    """
    ungrounded_edges: list[str] = []
    claim_dict = claim if isinstance(claim, dict) else {}
    schema = receipt_schema if receipt_schema is not None else load_receipt_schema()

    # Gate 1: Strict claim schema validation (rejects missing/extra/bad-type keys).
    claim_validator = Draft202012Validator(CLAIM_SCHEMA)
    schema_errors = sorted(claim_validator.iter_errors(claim), key=lambda e: list(e.path))
    schema_valid = len(schema_errors) == 0
    if not schema_valid:
        for err in schema_errors[:5]:
            loc = ".".join(str(p) for p in err.path) or "<root>"
            ungrounded_edges.append(f"schema_error:{loc}:{err.message[:80]}")

    # Gate 2: SHA-256 payload digest matches exact canonical bytes.
    payload_sha_claim = claim_dict.get("payload_sha256")
    payload_matches = (
        isinstance(payload_bytes, (bytes, bytearray))
        and verify_sha256_strict(bytes(payload_bytes), payload_sha_claim)
    )
    if not payload_matches:
        ungrounded_edges.append("payload_digest_mismatch_or_missing_bytes")

    # Gate 3: prev_row_hash strictly matches non-empty WAL tip hash.
    prev_hash_claim = _safe_hex64(claim_dict.get("prev_row_hash"))
    wal_tip_clean = _safe_hex64(wal_tip_hash)
    wal_matches = (
        prev_hash_claim is not None
        and wal_tip_clean is not None
        and hmac.compare_digest(prev_hash_claim, wal_tip_clean)
    )
    if not wal_matches:
        if wal_tip_clean is None:
            ungrounded_edges.append("wal_tip_empty_or_invalid")
        else:
            ungrounded_edges.append("prev_row_hash_mismatch_against_wal_tip")

    # Gate 4: Ed25519 signature verified against pinned public key.
    sig_ok = (
        schema_valid
        and verify_ed25519_signature(
            canonical_signing_message(claim_dict),
            claim_dict.get("signature_b64"),
            pinned_pubkey_pem,
        )
    )
    if not sig_ok:
        ungrounded_edges.append("signature_unverified_against_pinned_key")

    # Gate 5: Constructive adversarial falsification suite (parity + mutation checks).
    src_sha = _safe_hex40(claim_dict.get("source_sha"))
    org_sha = _safe_hex40(claim_dict.get("origin_sha"))
    ups_sha = _safe_hex40(claim_dict.get("upstream_sha"))
    parity_ok = src_sha is not None and src_sha == org_sha == ups_sha
    if not parity_ok:
        ungrounded_edges.append("source_origin_upstream_sha_drift_or_invalid")

    truncated_rejected = True
    delta_rejected = True
    if isinstance(payload_bytes, (bytes, bytearray)) and isinstance(payload_sha_claim, str):
        raw = bytes(payload_bytes)
        actual_hex = hashlib.sha256(raw).hexdigest()
        truncated_rejected = not verify_sha256_strict(raw, actual_hex[:16])
        delta_rejected = not verify_sha256_strict(raw + b"\x00", actual_hex)

    adversarial_ok = parity_ok and truncated_rejected and delta_rejected
    if not (truncated_rejected and delta_rejected):
        ungrounded_edges.append("digest_mutation_probe_failed")

    # Gate 6: Explicit target project scope & billing gate.
    target_project = claim_dict.get("target_project")
    billing_val = claim_dict.get("billing_enabled")
    billing_is_strict_true = billing_val is True  # reject "true" / 1 coercion
    scope_ok = (
        isinstance(target_project, str)
        and target_project == APPROVED_TARGET_PROJECT
        and target_project not in FORBIDDEN_PROJECTS
    )
    if not scope_ok:
        ungrounded_edges.append(f"scope_violation_or_unapproved_project:{target_project}")
    if not billing_is_strict_true:
        ungrounded_edges.append(f"billing_gate_not_clear:{billing_val!r}")
    scope_and_billing_ok = scope_ok and billing_is_strict_true

    gates = {
        "schema_valid": bool(schema_valid),
        "payload_sha256_matches_bytes": bool(payload_matches),
        "prev_row_hash_matches_wal_tip": bool(wal_matches),
        "signature_verified_against_pinned_key": bool(sig_ok),
        "adversarial_falsification_suite_passed": bool(adversarial_ok),
        "explicit_scope_and_billing_gate_clear": bool(scope_and_billing_ok),
    }
    failed_gates = [name for name, passed in gates.items() if not passed]
    all_passed = len(failed_gates) == 0

    now_iso = timestamp_utc or datetime.datetime.now(datetime.timezone.utc).isoformat()
    receipt: dict[str, Any] = {
        "mission_id": MISSION_ID,
        "execution_plane": EXECUTION_PLANE,
        "verifier_id": VERIFIER_ID,
        "timestamp_utc": now_iso,
        "target_project": target_project if isinstance(target_project, str) and target_project else "UNKNOWN",
        "status": 1 if all_passed else 0,
        "state": "ATTESTED" if all_passed else "HELD",
        "reason_code": "OK" if all_passed else "PROVENANCE_UNVERIFIED",
        "gates": gates,
        "failed_gates": failed_gates,
        "evidence": {
            "payload_sha256": _safe_hex64(payload_sha_claim),
            "prev_row_hash": prev_hash_claim,
            "wal_tip_hash": wal_tip_clean,
            "source_sha": src_sha,
            "origin_sha": org_sha,
            "upstream_sha": ups_sha,
            "billing_enabled": billing_val if isinstance(billing_val, bool) else None,
            "signature_alg": "Ed25519",
            "ungrounded_edges": ungrounded_edges,
        },
    }
    receipt["receipt_sha256"] = compute_receipt_sha256(receipt)

    # Validate emitted receipt against the canonical receipt schema before returning.
    Draft202012Validator(schema).validate(receipt)

    return receipt, (0 if all_passed else 2)


def append_receipt_if_attested(receipt: dict[str, Any], out_path: pathlib.Path) -> bool:
    """Append receipt as JSONL ONLY when status==1 and state=='ATTESTED'."""
    if receipt.get("status") != 1 or receipt.get("state") != "ATTESTED":
        return False
    schema = load_receipt_schema()
    Draft202012Validator(schema).validate(receipt)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(receipt, sort_keys=True) + "\n")
    return True


def _run_ro(cmd: list[str]) -> tuple[int, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    return proc.returncode, proc.stdout.strip()


def collect_live_snapshot(
    repo_root: pathlib.Path = DEFAULT_REPO_ROOT,
    controller_db: pathlib.Path = DEFAULT_CONTROLLER_DB,
    target_project: str = APPROVED_TARGET_PROJECT,
) -> tuple[dict[str, Any], bytes | None, str | None]:
    """Strictly read-only probe of local git, GitHub, controller.db, and GCP billing."""
    _, src_sha = _run_ro(["git", "-C", str(repo_root), "rev-parse", "HEAD"])
    _, org_sha = _run_ro(["gh", "api", "repos/ricardotgomes11/AgentK/commits/master", "--jq", ".sha"])
    _, ups_sha = _run_ro(["gh", "api", "repos/Genaixfi/AgentK/commits/master", "--jq", ".sha"])

    wal_tip: str | None = None
    if controller_db.exists():
        conn = sqlite3.connect(f"file:{controller_db}?mode=ro", uri=True)
        try:
            row = conn.execute(
                "SELECT sha256_hash FROM wal_chain ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            wal_tip = row[0] if row and isinstance(row[0], str) else None
        except sqlite3.Error:
            wal_tip = None
        finally:
            conn.close()

    billing_enabled: bool | None = None
    rc_bill, bill_raw = _run_ro(
        ["gcloud", "billing", "projects", "describe", target_project, "--format=json"]
    )
    if rc_bill == 0 and bill_raw:
        try:
            parsed = json.loads(bill_raw)
            val = parsed.get("billingEnabled")
            billing_enabled = val if isinstance(val, bool) else None
        except json.JSONDecodeError:
            billing_enabled = None

    claim: dict[str, Any] = {
        "mission_id": MISSION_ID,
        "target_project": target_project,
        "source_sha": src_sha,
        "origin_sha": org_sha,
        "upstream_sha": ups_sha,
        "billing_enabled": billing_enabled,
    }
    if wal_tip is not None:
        claim["prev_row_hash"] = wal_tip

    # No signed payload bytes or detached signature exist in live read-only probe.
    return claim, None, wal_tip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="External provenance verifier harness")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="Run read-only probe against live local/GCP state")
    mode.add_argument("--claim", type=pathlib.Path, help="Path to candidate claim JSON file")

    parser.add_argument("--payload", type=pathlib.Path, help="Path to canonical payload bytes")
    parser.add_argument("--wal-tip", type=str, default=None, help="Expected 64-char hex WAL tip hash")
    parser.add_argument("--pinned-pubkey", type=pathlib.Path, help="Path to pinned Ed25519 public key PEM")
    parser.add_argument("--schema", type=pathlib.Path, default=DEFAULT_SCHEMA_PATH, help="Receipt schema path")
    parser.add_argument("--append-receipt", type=pathlib.Path, help="Append JSONL receipt ONLY if status=1")
    args = parser.parse_args(argv)

    schema = load_receipt_schema(args.schema)

    if args.live:
        claim, payload_bytes, wal_tip = collect_live_snapshot()
        pubkey_pem = args.pinned_pubkey.read_bytes() if args.pinned_pubkey else None
    else:
        claim = json.loads(args.claim.read_text(encoding="utf-8"))
        payload_bytes = args.payload.read_bytes() if args.payload else None
        wal_tip = args.wal_tip
        pubkey_pem = args.pinned_pubkey.read_bytes() if args.pinned_pubkey else None

    try:
        receipt, exit_code = evaluate_claim(
            claim,
            payload_bytes=payload_bytes,
            wal_tip_hash=wal_tip,
            pinned_pubkey_pem=pubkey_pem,
            receipt_schema=schema,
        )
    except ValidationError as exc:
        sys.stderr.write(f"Receipt schema validation failure: {exc.message}\n")
        return 3

    if args.append_receipt and exit_code == 0:
        append_receipt_if_attested(receipt, args.append_receipt)

    print(json.dumps(receipt, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
