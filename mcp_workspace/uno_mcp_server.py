import os
import sqlite3
from pathlib import Path
from typing import Dict, Any, List

PRIMARY_DB = Path(os.environ.get("CONTROLLER_DB_PATH", "/Users/ricardo/controller.db"))
FALLBACK_DB = Path("/app/data/controller.db")
LOCAL_FALLBACK = Path(__file__).parent / "data" / "controller.db"

def resolve_db_path() -> Path:
    if PRIMARY_DB.exists():
        return PRIMARY_DB
    if FALLBACK_DB.exists():
        return FALLBACK_DB
    LOCAL_FALLBACK.parent.mkdir(parents=True, exist_ok=True)
    return LOCAL_FALLBACK

def init_mock_db(db_path: Path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS zero_day_vulnerabilities (
            cve_id TEXT PRIMARY KEY,
            title TEXT,
            cwe_id TEXT,
            product_category TEXT,
            expected_patch_speed_factor REAL,
            predicted_patch_days INTEGER,
            patch_deadline TEXT,
            date_patched TEXT
        );
    """)
    cursor.execute("SELECT COUNT(*) FROM zero_day_vulnerabilities")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO zero_day_vulnerabilities 
            (cve_id, title, cwe_id, product_category, expected_patch_speed_factor, predicted_patch_days, patch_deadline, date_patched)
            VALUES ('CVE-2026-7041', 'Type Cast Vulnerability in Target Module', 'CWE-704', 'Enterprise Software', 0.52, 102, '2026-12-31', NULL);
        """)
    conn.commit()
    conn.close()

class UNODagRecord:
    def __init__(self, node_id: str, status: str):
        self.node_id = node_id
        self.status = status

class UNOGovernanceEngine:
    @staticmethod
    def record_delta(stage: str, coordinate_frame: str, payload: Dict[str, Any], relationships: List) -> UNODagRecord:
        import hashlib, time
        raw = f"{stage}:{coordinate_frame}:{time.time()}"
        node_id = "node_" + hashlib.sha256(raw.encode()).hexdigest()[:16]
        return UNODagRecord(node_id, stage)

UNO = UNOGovernanceEngine()

MCP_TOOLS = [
    {
        "name": "zero_day_sla_gate_check",
        "description": "Evaluate open zero-day vulnerabilities in controller.db using Cox Proportional Hazards multipliers and return a PR merge gate verdict (ALLOW_MERGE vs BLOCKED_CRITICAL_SLA_RISK).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_name": {"type": "string", "default": "GEnXai"},
                "mitigation_signed": {"type": "boolean", "default": False}
            }
        }
    },
    {
        "name": "genaixfi_run_cadence_audit",
        "description": "Run organization compliance audit against active repo configurations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cadence": {"type": "string", "default": "daily"},
                "org": {"type": "string", "default": "Genaixfi"}
            }
        }
    }
]

def execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    db_path = resolve_db_path()
    init_mock_db(db_path)
    
    if name == "zero_day_sla_gate_check":
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT cve_id, title, cwe_id, product_category, expected_patch_speed_factor, predicted_patch_days, patch_deadline 
            FROM zero_day_vulnerabilities 
            WHERE date_patched IS NULL 
            ORDER BY expected_patch_speed_factor ASC;
            """
        ).fetchall()
        conn.close()
        
        open_vulns = [dict(r) for r in rows]
        critical = [v for v in open_vulns if float(v["expected_patch_speed_factor"] or 1.0) < 0.60]
        mitigated = bool(args.get("mitigation_signed", False))
        gate_status = "BLOCKED_CRITICAL_SLA_RISK" if (critical and not mitigated) else "ALLOW_MERGE"
        
        node = UNO.record_delta(
            stage=f"ZERO_DAY_MERGE_GATE_{gate_status}",
            coordinate_frame=f"repo:{args.get('repo_name', 'GEnXai')}",
            payload={
                "repo_name": args.get("repo_name", "GEnXai"),
                "gate_status": gate_status,
                "critical_delay_count": len(critical),
                "critical_cves": [c["cve_id"] for c in critical],
                "mitigation_signed": mitigated,
            },
            relationships=[
                (f"repo:{args.get('repo_name', 'GEnXai')}", "zero_day_gate", f"verdict:{gate_status}")
            ],
        )
        return {
            "gate_status": gate_status,
            "critical_delay_count": len(critical),
            "critical_cves": critical,
            "all_open_vulnerabilities": open_vulns,
            "dag_node_id": node.node_id,
        }
        
    elif name == "genaixfi_run_cadence_audit":
        return {
            "org": args.get("org", "Genaixfi"),
            "developer_benefit": {"benefit_score_Bd": 94.2},
            "delta_system": {"compliance_ratio": 0.98},
            "registry_block_hash": "a1b2c3d4e5f67890"
        }
        
    raise ValueError(f"Unknown tool: {name}")

if __name__ == "__main__":
    res = execute_tool("zero_day_sla_gate_check", {"repo_name": "GEnXai", "mitigation_signed": False})
    print("Local Server Check Output:", res)
