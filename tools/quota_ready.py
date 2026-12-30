"""Bind the tested implementation to the previously registered cohort."""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lab.storage import canonical, digest, read
from lab.world import ROOT
from tools.check_quota_registration import load as strict_config
from tools import quota_batch as unit
from tools import quota_protocol as protocol
from tools import quota_registration as record
from tools.quota_seal import STAGES, Schedule
from tools.screen_capture import valid_hash
from tools.write_reference import require

READY = "config/quota-ready.json"
LOCK_REVISION = "6a21117b517bd992ffe2feeef20b3e10d114b3ad"
LOCK_SIGNATURE = "1b460278e803fca074ff7b084eb58b644006722a75af3ba200366805223f7f36"
COLLECTION = (
    protocol.LOCK, "tools/check_quota_registration.py", "tools/quota_seal.py",
    "tools/check_quota_queues.py", "tools/check_quota_blind.py", "tools/quota_store.py",
    "tools/quota_study.py",
)
CORE = (
    *COLLECTION, "tools/quota_ready.py", "tools/quota_recovery.py",
    "config/quota-supplement.json", "config/quota-verification.json", "config/quota-robustness.json",
    "docs/quota-sensitivity.md", "docs/quota-replay.md", "docs/quota-reconstruction.md",
    "docs/quota-example.md", "docs/quota-robustness.md",
    "lab/quota_stats.py", "lab/quota_mechanism.py", "lab/quota_prices.py",
    "lab/quota_lottery.py", "lab/quota_sensitivity.py",
    "tools/quota_evidence.py", "tools/quota_analyze.py", "tools/quota_extremes.py", "tools/quota_rebuild.py",
    "tools/check_quota_math.py", "tools/check_quota_facts.py", "tools/check_quota_raw.py",
    "tools/check_quota_intervals.py", "tools/check_quota_shuffle.py", "tools/check_quota_tickets.py",
    "tools/check_quota_bills.py", "tools/check_quota_limits.py", "tools/check_quota_cold.py",
    "lab/quota_robustness.py", "tools/quota_robustness.py", "tools/check_quota_robustness.py",
    "lab/quota_sheet.py", "lab/screen_wire.py", "tools/quota_sheet.py",
    "web/screen_queue.js", "web/quota_queue.js", "tests/check_quota_queue.js",
    "tests/test_quota_sheet.py", "docs/quota-reader.md",
    "config/quota-opportunity-plan.json", "docs/quota-opportunities.md",
    "lab/quota_opportunities.py", "tools/quota_opportunities.py", "tools/check_quota_opportunities.py",
    "tests/test_quota_opportunities.py",
)
OFFSETS = {"recovery": 10004, "integration": 10005, "engineering": 10008}
COLD_PHASES = ("visible", "prefix", "census", "flat", "audit", "price")


def fixture(role, *, train=False):
    """Disjoint test populations. Their receipts cannot satisfy any formal binding."""
    require(role in OFFSETS, "unknown evaluation role")
    plan, design, signature = record.verify(train=train)
    require(signature == LOCK_SIGNATURE, "changed cohort")
    _, sizing = protocol.inputs()
    identities = tuple(protocol.expand(sizing[role]))
    require(set(identities).isdisjoint(design["chosen"]["training"]), "fixture inside formal panel")
    start = OFFSETS[role]
    group = tuple(range(start, start+len(identities)//8))
    require(set(group).isdisjoint(range(design["chosen"]["blocks"])), "fixture lottery reused")
    key = digest(dict(schema="quota-engineering/1", role=role, sources=protocol.source_hashes(COLLECTION),
                      sample=signature, identities=identities, numbers=group))
    return plan, Schedule(signature, key, identities, group, group[:1], start)


def verify_fixture(role, data):
    _, schedule = fixture(role)
    require(set(data) == {"role", "experiment", "units", "seals", "science"}
            and data["role"] == role and data["experiment"] == schedule.experiment,
            "wrong engineering validation")
    counts = {p: len(schedule.blocks(p))*len(unit.parts(p)) for p in unit.PHASES}
    require(canonical(counts) == canonical(data["units"]) and set(data["seals"]) == set(STAGES)
            and set(data["science"]) == set(unit.PHASES)
            and all(valid_hash(v) for group in ("seals", "science") for v in data[group].values()),
            "incomplete engineering receipts")


def verify_cold(receipt, proof):
    """Require the six independently simulated digests for the extra 32 seeds."""
    require(set(proof) == {"blocks", "seeds", "positions", "endpoints", "ordered", "scientific"}
            and valid_hash(proof["ordered"])
            and canonical([proof[k] for k in ("blocks", "seeds", "positions", "endpoints")])
            == canonical([4, 32, 288, 1152])
            and proof["scientific"] == {k: receipt["science"][k] for k in COLD_PHASES},
            "independent engineering reconstruction")


def validate(checks):
    require(set(checks) == {"privacy", "recovery", "integration", "engineering", "cold", "regression"},
            "validation coverage")
    privacy = checks["privacy"]
    require(privacy["canaries"]["rejected"] == 44 and privacy["canaries"]["changed_views"] == 3
            and privacy["canaries"]["isolated_requests"] == 6 and privacy["causal"]["cutoffs"] == 9
            and len(privacy["canaries"]["decisions"]) == 4
            and all(valid_hash(h) for h in privacy["canaries"]["decisions"])
            and valid_hash(privacy["causal"]["checks"]) and valid_hash(privacy["controls"]["orders"])
            and privacy["controls"]["methods"] == ["history_flag", "weighted_flag", "weighted", "random"]
            and privacy["causal"]["masked_windows"] == 36 and privacy["controls"]["blocks"] == 512
            and privacy["controls"]["original_seats"] == 3573 and privacy["controls"]["eligible"] == 36608,
            "information boundary evidence")
    recovery = checks["recovery"]
    require(set(recovery) == {"continuous", "resumed", "events"}
            and canonical(recovery["continuous"]) == canonical(recovery["resumed"])
            and recovery["events"] == ["stopped_after_visible", "terminated_before_replace",
                "fragment_isolated", "stopped_during_audit", "four_original_units_resumed"],
            "recovery comparison")
    verify_fixture("recovery", recovery["resumed"])
    verify_fixture("integration", checks["integration"])
    verify_fixture("engineering", checks["engineering"])
    verify_cold(checks["engineering"], checks["cold"])
    tests = checks["regression"]
    require(set(tests) == {"commands", "passed", "failed", "skipped"}
            and type(tests["passed"]) is int and tests["passed"] > 0
            and canonical([tests["failed"], tests["skipped"]]) == "[0,0]"
            and tests["commands"] and all(type(v) is str and v.startswith("python ")
            for v in tests["commands"]), "implementation test receipt")


def supplements():
    """Fail before collection if any supplemental registration is ambiguous."""
    supplement = strict_config("quota-supplement")
    verification = strict_config("quota-verification")
    diagnostic = strict_config("quota-robustness")
    opportunities = strict_config("quota-opportunity-plan")
    require(supplement["schema"] == "quota-pre-observation-diagnostics/1"
            and supplement["specified"] == "after cohort commitment and before any prospective observation"
            and supplement["parent"] == verification["registration"] == LOCK_SIGNATURE
            and supplement["conditional_tickets"]["pair"] == ["quota_p", "history_flag"]
            and supplement["conditional_tickets"]["budget_percent"] == 5
            and set(supplement["timing"]) == {"population", "extra_sort_charge", "scope"}
            and verification["schema"] == "quota-extra-verification/1"
            and verification["independent"]["stages"] == list(COLD_PHASES)
            and diagnostic["registration"] == LOCK_SIGNATURE and diagnostic["budget_percent"] == 5
            and diagnostic["map_subsets"]["masks"] == list(range(1, 8)),
            "additional checks or timing specification")
    require(opportunities["registration"] == LOCK_SIGNATURE and opportunities["budget_percent"] == 5
            and opportunities["schema"] == "quota-fixed-opportunities/1"
            and opportunities["pairs"] == {"history": ["history_flag", "history_p"],
                                              "quota": ["quota_flag", "quota_p"]},
            "opportunity specification")


def build(revision, created, checks):
    """Pure constructor. Source hashes exclude all future observed measurements."""
    require(re.fullmatch("[0-9a-f]{40}", revision) and revision != LOCK_REVISION, "code Git revision")
    data = read(ROOT/protocol.LOCK)
    at = datetime.fromisoformat(created)
    require(at.utcoffset() is not None and at.utcoffset().total_seconds() == 28800
            and at >= datetime.fromisoformat(data["design"]["provenance"]["locked_at"]),
            "code lock time")
    validate(checks)
    supplements()
    require(len(CORE) == len(set(CORE)) and READY not in CORE, "source inventory")
    files = protocol.source_hashes(CORE)
    body = dict(schema="quota-ready/1", registration=LOCK_SIGNATURE, registration_revision=LOCK_REVISION,
                source=revision, registered_at=created, files=files, checks=checks)
    return dict(body=body, sha256=digest(body))


def registered(*, train=False):
    require((ROOT / READY).is_file(), "024 implementation not registered")
    plan, design, signature = record.verify(train=train)
    doc = read(ROOT / READY)
    body = doc["body"]
    require(signature == LOCK_SIGNATURE and body["registration"] == signature
            and canonical(doc) == canonical(build(body["source"], body["registered_at"], body["checks"]))
            and (ROOT/READY).read_bytes() == (canonical(doc)+"\n").encode("utf-8"),
            "implementation registration differs")
    return plan, design, signature, doc["sha256"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--train", action="store_true", help="also check the exact collection interpreter")
    _, design, locked, run = registered(**vars(cli.parse_args()))
    print("cohort", locked)
    print("implementation", run)
    print("blocks", design["chosen"]["blocks"])
