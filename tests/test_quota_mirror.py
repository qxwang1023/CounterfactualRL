"""Boundary tests for the post-census verifier. No process or training is needed."""
from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace as Bag
import unittest

from tools import check_quota_mirror as m
from tools import check_screen_mirror as old

f = m.f


def fake(seed, index, trace):
    rows, details = [], []
    for j in range(9):
        slot = index*9+j
        rows.append(dict(values=[100+slot, 99+slot, 98+slot, 97+slot], first=2, proof=f.key(["full", slot]),
                         column=f.key(["column", slot]), resets=[1, 2]))
        details.append(dict(choices=[[1, 2, 1, 2, 0]], path=[1, 2, 3, 4, 5], extra=0, q=f.key(slot)))
    return dict(index=index, anchors=[f.key([seed, i]) for i in range(3)], positions=rows,
                traces=[{"slot": slot} for slot in trace]), details


def inputs(timed):
    s = f.Roster(f.key("program"), f.key("experiment"), tuple(range(8)), (71,) if timed else (),
                 (), 100000, offset=71)
    pool = tuple(range(71))
    block = Bag(pool=pool, picks=lambda name: [2, 1, 70] if name == "quota_p" else [9, 2, 1])
    receipts = {71: {"rank": f.key("rank")}}
    docs = {k: dict(sha256=f.key(k)) for k in ("queues", "paid")}
    dataset = Bag(items=[block], receipts=receipts, docs=docs, roster=s)
    contents, traces = m.simulate(fake, s.seeds(71), {}, lambda: None)
    assert not traces
    values = m.attach(dataset, 71, contents)
    for k in f.PHASES:
        if k in values:
            addr = m.raw.binding(dataset, s.task(71, k))
            receipts[71][k] = f.key([addr, values[k]])
    base = {k: f.key([receipts[n][k] for n in s.sequence(k)]) for k in m.PHASES}
    dataset.body = lambda tag: {"metadata": {"scientific": base}}
    return dataset, contents


class MirrorProtocol(unittest.TestCase):
    def test_only_initial_identity_sent(self):
        record, details = fake(3, 2, [18, 24])
        response = f.reg.encode(dict(record=record, details=details))
        proc = Bag(stdin=BytesIO(), stdout=BytesIO(response+b"\n"))
        self.assertEqual(m.ask(proc, 3, 2, [18, 24]), (record, details))
        self.assertEqual(proc.stdin.getvalue(), b'{"index":2,"seed":3,"trace":[18,24]}\n')
        for line in (b"", response+b" ", b'{"k":0,"k":2}', b'{"extra":1}',
                     f.reg.encode(dict(record=record, details=details[:-1]))):
            with self.assertRaises(ValueError):
                m.ask(Bag(stdin=BytesIO(), stdout=BytesIO(line)), 3, 2, [18, 24])
        with self.assertRaisesRegex(ValueError, "coverage"):
            m.ask(Bag(stdin=BytesIO(), stdout=BytesIO(response)), 3, 2, [24, 18])

    def test_trace_slots_and_full_seed_group(self):
        request = m.assigned({"none": None, "a": dict(number=71, missed=71, selected=63),
                              "b": dict(number=71, missed=71, selected=None),
                              "c": dict(number=71, missed=0, selected=9)})
        self.assertEqual(request, {71: {7: {63, 71}, 0: {0}, 1: {9}}})
        for bad in (-1, 72, 2.0, False):
            with self.assertRaisesRegex(ValueError, "trace slot"):
                m.assigned({"x": dict(number=71, missed=bad, selected=None)})
        for bad in (range(7), range(9), [1]*8):
            with self.assertRaisesRegex(ValueError, "block"):
                m.simulate(fake, bad, {}, lambda: None)
        ds, _ = inputs(True)
        record, examples = m.one_block(ds, 71, fake, request[71])
        self.assertEqual(record["number"], 71)
        self.assertEqual([t["slot"] for x in examples for t in x["traces"]], [0, 9, 63, 71])
        for bad in (70, 72, False):
            with self.assertRaisesRegex(ValueError, "unknown block"):
                m.one_block(ds, bad, fake)

    def test_different_masks_payments_and_ordered_aggregation(self):
        for timed in (False, True):
            ds, data = inputs(timed)
            full = m.attach(ds, 71, data)
            self.assertEqual(set(full["audit"]), set(f.RULES))
            self.assertEqual([v[0] for v in full["audit"]["quota_p"]], [2, 1, 70])
            self.assertEqual(full["audit"]["quota_p"][0], [2, 99, 2, 0, 2, f.key(2)])
            self.assertEqual(full["audit"]["history_flag"][1], full["audit"]["quota_p"][0])
            self.assertEqual("price" in full, timed)
            if timed:
                self.assertEqual(full["price"]["positions"], list(range(71)))
            proof = m.proof(ds, 71, data)
            self.assertEqual(proof, m.one_block(ds, 71, fake)[0])
            self.assertEqual(m.complete(ds, [proof])["endpoints"], 288)
            with self.assertRaisesRegex(ValueError, "roster"):
                m.complete(ds, [proof, proof])
            for key in full:
                other = deepcopy(proof)
                other["scientific"][key] = "0"*64
                with self.assertRaisesRegex(ValueError, "aggregate"):
                    m.complete(ds, [other])
            ds.items[0].picks = lambda tag: [2, 1, 70]
            with self.assertRaisesRegex(ValueError, "audit"):
                m.proof(ds, 71, data)

    def test_mutations_in_each_scientific_column(self):
        ds, clean = inputs(True)
        for key in ("visible", "census", "flat", "prefix"):
            bad = deepcopy(clean)
            bad[key]["extra"] = True
            with self.assertRaisesRegex(ValueError, key):
                m.proof(ds, 71, bad)
        ds.docs["paid"]["sha256"] = f.key("different")
        with self.assertRaisesRegex(ValueError, "census"):
            m.proof(ds, 71, clean)
        for value in (-1, True, 1.5, f.denominator(0)+1):
            items = [fake(i, i, []) for i in range(8)]
            items[0][0]["positions"][0]["values"][1] = value
            with self.assertRaisesRegex(ValueError, "endpoint"):
                m.combine(items)

    def test_no_excerpt_as_old_confirmation(self):
        with self.assertRaisesRegex(ValueError, "complete cohort"):
            old.summary([{"number": 0}])
        for v in (-1, 512, True):
            with self.assertRaisesRegex(ValueError, "023 block"):
                old.block(None, v, fake)


if __name__ == "__main__":
    unittest.main()
