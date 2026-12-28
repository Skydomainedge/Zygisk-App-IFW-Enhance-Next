#!/usr/bin/env python3
"""Verify business-dex build integrity, class definitions, and host contracts."""
import hashlib
import json
import os
import pathlib

test = os.environ.get("GUARD_BYPASS_SCENARIO_TEST") == "1"
D = pathlib.Path(__file__).resolve().parent
l = json.loads((D / ("LATEST-GUARD_DISABLED_TEST_ONLY.json" if test else "LATEST.json")).read_text(encoding="utf-8"))
O = D / "build" / l["run_id"]
r = json.loads((O / "receipt.json").read_text(encoding="utf-8"))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

expected_status = (
    "PASS_GUARD_DISABLED_TEST_ONLY_JAVA_BUSINESS_DEX_NO_DEVICE_TEST"
    if test
    else "PASS_COMPLETE_JAVA_BUSINESS_DEX_PRODUCTION_CANDIDATE_NO_DEVICE_TEST"
)
assert r["run_id"] == l["run_id"] and r["status"] == l["status"] == expected_status
for n, h in {**r["inputs"], **r.get("generated_log_only_sources", {})}.items():
    assert sha(pathlib.Path(n)) == h, ("changed input", n)
for n, h in r["artifacts"].items():
    assert sha(O / n) == h, ("changed artifact", n)
assert all(s["exit"] == 0 for s in r["steps"])

c = json.loads((O / "contract-results.json").read_text(encoding="utf-8"))
assert c["status"] == "PASS_HOST_MOCK_NOT_ANDROID" and c["proxy_int_long_no_l2i"] and all(s["exit"] == 0 for s in c["steps"])
assert (O / "dex/classes.dex").read_bytes()[:4] == b"dex\n"
defs = json.loads((O / "dex-classes.json").read_text(encoding="utf-8"))
assert len(defs) == r["defined_classes"] >= 35
assert not any(x.startswith(("Landroid/", "Lcom/android/")) or "StackUtils" in x for x in defs)
assert "return true;" in (D / "src/com/github/kr328/ifw/BusinessActivation.java").read_text(encoding="utf-8")
assert "clearCallingIdentity(" not in (D / "src/com/github/kr328/magic/util/BinderUtils.java").read_text(encoding="utf-8")
print(f"VERIFIED {O.name} complete source-built business DEX ({len(defs)} definitions, host contracts PASS)")
