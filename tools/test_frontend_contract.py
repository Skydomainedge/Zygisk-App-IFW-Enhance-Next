#!/usr/bin/env python3
"""Validate consistency of `contracts/frontend-lifecycle-spec.json` against cross-domain contracts."""
import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_json(rel: str) -> dict:
    p = REPO_ROOT / rel
    if not p.is_file():
        raise AssertionError(f"Missing contract file: {rel}")
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    fe = load_json("contracts/frontend-lifecycle-spec.json")
    train = load_json("contracts/release-train.json")
    guard_schema = load_json("contracts/guard-protocol-v1.schema.json")

    assert fe.get("schema") == 1, f"Unexpected frontend spec schema: {fe.get('schema')}"

    # 1. Cross-contract alignment with release-train.json & guard-protocol-v1.schema.json
    pc = train["pairing_contract"]
    tp = fe["target_platform"]
    assert tp["min_sdk"] == pc["min_sdk"], "frontend min_sdk diverges from release-train.json"
    assert tp["target_sdk"] == pc["target_sdk"], "frontend target_sdk diverges from release-train.json"
    assert tp["edge_to_edge_required"] is True
    assert tp["predictive_back_required"] is True

    vpg = fe["version_pairing_guard"]
    assert vpg["module_id"] == pc["module_id"], "version_pairing_guard module_id mismatch"
    assert vpg["guard_protocol_version"] == pc["guard_protocol_version"], "guard_protocol_version mismatch"
    assert guard_schema["properties"]["protocol"]["const"] == vpg["guard_protocol_version"]

    # 2. Hard performance & safety budgets (UI stability + zero main-thread I/O)
    pb = fe["performance_budgets"]
    assert pb["main_thread_io_ms"] == 0, "main_thread_io_ms MUST be 0"
    assert pb["main_thread_su_exec_allowed"] is False, "su on main thread MUST be forbidden"
    assert 0 < pb["frame_budget_120hz_ms"] <= 8.34
    assert 0 < pb["frame_budget_60hz_ms"] <= 16.68
    assert pb["cold_start_ttid_ms"] <= 500
    assert pb["icon_decode_max_parallelism"] >= 1

    # 3. Concurrency tier invariants
    tiers = fe["concurrency_tiers"]
    assert tiers["R1_frame_sync"]["max_duration_ms"] < pb["frame_budget_120hz_ms"]
    assert tiers["R2_reactive_live"]["write_gate_cache_ttl_ms"] == 0, "write gate MUST NEVER be cached"
    assert tiers["R2_reactive_live"]["background_polling_allowed"] is False, "background su polling MUST be disabled"
    assert tiers["A1_cancellable_async"]["cancellable"] is True
    saf = tiers["A1_cancellable_async"]["operations"]["saf_backup_decode_preview"]
    assert saf["max_bytes"] == 8388608 and saf["max_entries"] == 20000
    assert saf["direct_apply_without_preview_allowed"] is False

    a2 = tiers["A2_atomic_transaction"]
    assert a2["phase1_preflight_cancellable"] is True
    assert a2["phase2_commit_non_cancellable"] is True
    assert a2["require_live_write_gate_before_commit"] is True
    assert a2["require_deterministic_sorted_xml"] is True
    assert a2["require_post_apply_pms_and_count_verify"] is True

    # 4. State machine & decoupling invariants
    sm = fe["state_machines"]
    assert sm["preserve_previous_snapshot_during_refresh"] is True
    assert sm["single_boolean_status_collapse_allowed"] is False
    assert set(sm["diagnostic_states"]) >= {"Initial", "Probing", "Verified", "Degraded", "Error"}
    assert set(sm["apply_transaction_states"]) >= {
        "Idle", "PreviewingDiff", "CheckingWriteGate", "ApplyingAtomic", "VerifyingPostApply", "Succeeded", "BlockedByGuard", "Failed"
    }

    dec = fe["decoupling_rules"]
    assert "zygisk-module" in dec["ui_forbidden_imports"]
    assert "java.lang.ProcessBuilder" in dec["ui_forbidden_imports"]
    assert "managerintegration.RootClient" in dec["ui_forbidden_imports"]
    assert "androidx.compose" in dec["core_protocol_forbidden_ui_dependencies"]
    assert dec["require_process_death_draft_survival"] is True
    assert dec["require_uninstalled_rule_retention"] is True

    # 5. Visual craft & accessibility invariants
    vis = fe["visual_and_stability_tokens"]
    assert vis["safety_semantic_colors_locked_against_monet_drift"] is True
    assert vis["wcag_min_text_contrast"] >= 4.5
    assert vis["wcag_min_non_text_contrast"] >= 3.0
    assert vis["respect_reduced_motion_and_animator_scale"] is True
    assert vis["min_font_scale_tested"] >= 2.0
    assert vis["zero_layout_shift_on_refresh"] is True
    assert vis["color_only_status_encoding_allowed"] is False

    # 6. Verify contract markdown and bilingual mirrored handbooks exist
    for rel in (
        "contracts/frontend-architecture-contract.md",
        "docs/zh/FRONTEND_CONTRACT.md",
        "docs/en/FRONTEND_CONTRACT.md",
    ):
        assert (REPO_ROOT / rel).is_file(), f"Missing frontend contract doc: {rel}"

    print("PASS test_frontend_contract: frontend lifecycle spec, cross-contract alignment & invariants verified")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FRONTEND_CONTRACT_FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
