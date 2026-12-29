"""Link sensitivity checks to the exact cases, costs and pre-outcome decision set."""
from __future__ import annotations

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lab import screen_sheet
from lab.storage import canonical, digest, read, write
from tools import check_screen_math as counts
from tools import check_screen_pairs as reverse
from tools import check_screen_time as prices
from tools import check_screen_witness as witnesses
from tools import screen_evidence as evidence
from tools import screen_read as reader, screen_reassign, screen_results, screen_summary
from tools.screen_rank import RATES
from tools.write_reference import require
from tools.write_runtime import batch, check_stop

FILE = "config/screen-checks.json"
SCHEMA = "audit-reader-checks/1"


def changed_seats(blocks, bound, curve):
    """A target on an unchanged seat cannot distinguish the two rules."""
    result = {}
    for rate in RATES:
        count = Counter()
        for block in blocks:
            a, b = (set(block.queue.selected(k, rate)) for k in ("weighted", "weighted_flag"))
            left, right = a-b, b-a
            require(len(left) == len(right), "unequal audit counts")
            first, second = len(left & block.positive), len(right & block.positive)
            count.update(seats=len(a), retained=len(a & b), changed=len(left), different_blocks=int(a != b),
                         common_hits=len(a & b & block.positive), primary_only=first, flag_only=second,
                         better_blocks=int(first > second), worse_blocks=int(first < second))
        expected = bound[str(rate)]
        require(set(expected) == {"changed", "different_blocks", "seats"}
                and all(count[k] == v for k, v in expected.items()), "changed pre-outcome bound")
        point = curve[str(rate)]
        require(count["seats"] == point["audits"] == count["retained"]+count["changed"]
                and count["common_hits"]+count["primary_only"] == point["hits"]
                and count["common_hits"]+count["flag_only"] == point["controls"]["weighted_flag"]["hits"],
                "replacement totals")
        result[str(rate)] = dict(count)
    return result


def collect(progress=None):
    check_stop()
    with batch() as guard:
        panels = reader.load(guard)
        estimates = evidence.packet(ROOT / screen_results.RESULTS)
        study = estimates["body"]
        require(panels.identification == study["inputs"] and screen_summary.costs(panels) == study["costs"],
                "changed analysis")
        before = read(ROOT / screen_sheet.COMMITMENT)
        require(digest(before["body"]) == before["sha256"] and
                before["body"]["seal"] == panels.identification["seal"], "wrong prospective reader")
        difference = changed_seats(panels.main, before["body"]["weighted_flag_replacements"], study["curve"])
        cost = prices.derive(panels.main, study["costs"])
        require(cost["exact_uniform"] == study["primary"]["controls"]["uniform"]["expected_or_observed"],
                "uniform price anchor")
        del panels
    if progress:
        progress("prices", guard.elapsed(), guard.peak)
    with batch() as guard:
        pair = reverse.verify(guard)
        alt = study["diagnostics"]["reverse"]
        require(all(pair["reverse"][k] == alt[k] for k in ("targets", "hits", "missed"))
                and pair["counts"]["audits"] == alt["audits"], "different reverse seats")
    if progress:
        progress("reversal", guard.elapsed(), guard.peak)
    with batch() as guard:
        conditional = screen_reassign.verify_public()
        check = evidence.packet(ROOT / screen_reassign.FILE)
        require(digest(conditional) == check["sha256"], "unbound examples")
    if progress:
        progress("compatible", guard.elapsed(), guard.peak)
    one_step = witnesses.verify()
    with batch() as guard:
        # Recreate every lottery with independent menu counts and rank permutations.
        design, registration = counts.read("screen-lock.json")
        packet, seal = counts.read("screen-queues.json")
        truth, checksum = counts.read("screen-outcomes.json")
        require(all(study["inputs"][k] == v for k, v in
                    (("registration", registration), ("seal", seal), ("outcomes", checksum))), "lottery inputs")
        queues = counts.blind_phase(packet["blocks"], set(design["chosen"]["secondary_blocks"]))
        laws = counts.lotteries(queues, truth["blocks"], study["primary"])
    if progress:
        progress("lotteries", guard.elapsed(), guard.peak)
    inputs = dict(estimates=estimates["sha256"], reader=before["sha256"], witness=one_step["sha256"],
                  conditional=check["sha256"], examples=conditional["inputs"]["cases"], pairs=pair["sha256"])
    return evidence.envelope(dict(schema=SCHEMA, inputs=inputs, pairs=pair, prices=cost,
                                  lotteries=laws, replacements=difference))


def verify(*, export=False, progress=None):
    doc = collect(progress)
    with batch():
        path = ROOT / FILE
        require(path.resolve() == path, "unexpected reader proof path")
        if export and not path.exists():
            write(path, doc)
        require(evidence.packet(path)["sha256"] == doc["sha256"], "reader checks changed")
    return doc


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="create missing public summaries once")
    args = parser.parse_args()
    def status(name, elapsed, peak):
        print(f"{name}: {elapsed:.3f} s, peak {peak:.1f} MiB", flush=True)
    doc = verify(export=args.export, progress=status)
    print(canonical(dict(sha256=doc["sha256"], replacements=doc["body"]["replacements"]["10"])))
