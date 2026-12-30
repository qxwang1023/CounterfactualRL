"""Recheck the registered quota diagnostics, group probabilities and extreme trajectories.

Run with python -I -S. Each supplemental reader also has a separate CLI. This
entry point reads and reconstructs all the decisions just once for the three
checks, so they must agree on the same paid set and post-audit census.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

if __package__:
    from . import check_quota_cold as cold, check_quota_facts as facts
    from . import check_quota_opportunities as opportunities, check_quota_robustness as robustness
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_quota_cold as cold
    import check_quota_facts as facts
    import check_quota_opportunities as opportunities
    import check_quota_robustness as robustness


def verify(directory, roster, *, progress=None):
    data = facts.read(directory, roster)
    expected = data.docs["results"]["sha256"]
    outcome = {"blocks": len(data.items), "results": expected}
    for name, filter_ in (("diagnostics", robustness.verify), ("opportunities", opportunities.verify),
                          ("extremes", cold.examples)):
        facts.Watch(name)()
        record = facts.public(directory, name)
        facts.same(record["body"]["results"], expected, "different result set for "+name)
        outcome[name] = filter_(data, record)
        if progress:
            progress(name, outcome[name])
    return outcome


if __name__ == "__main__":
    result = verify(facts.ROOT/"config", facts.registered())
    facts.check(not any(k == "lab" or k.startswith("lab.") for k in sys.modules),
                "producer code loaded in the independent reader")
    print(json.dumps(result, sort_keys=True))
