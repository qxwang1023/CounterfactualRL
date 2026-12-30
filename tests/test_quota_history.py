"""Time-independent ordering and immutable sources, without requiring Git on CI."""
from copy import deepcopy
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import check_quota_history as history


def revision(i):
    return f"{i:040x}"


def linear():
    path = [history.BASE, revision(1), revision(2), history.REGISTRATION, *map(revision, range(4, 16))]
    walk = "\n".join(b+" "+a for a, b in zip(path, path[1:]))
    return history.ancestry(walk, path[0], path[-1])


def examples():
    names = ["lock"]+[k for group in history.GATES for k in group]
    ids = {k: sha256(k.encode()).hexdigest() for k in names}
    records = {
        "lock": dict(provenance=dict(baseline=history.BASE), chosen=dict(training=list(range(16)))),
        "ready": dict(registration_revision=history.REGISTRATION, registration=ids["lock"]),
    }
    common = dict(experiment=ids["ready"], registration=ids["lock"])
    previous = None
    for tag in ("seats", "queues", "paid", "outcomes", "costs"):
        records[tag] = dict(**common, blocks=[{}, {}], previous=previous)
        previous = ids[tag]
    records["reader-lock"] = dict(**common, seats=ids["seats"], queues=ids["queues"])
    records["results"] = dict(**common, outcomes=ids["outcomes"])
    for tag in ("timing", "diagnostics", "extremes", "opportunities"):
        records[tag] = dict(results=ids["results"])
    records["timing"]["costs"] = ids["costs"]
    records["opportunities"]["timing"] = ids["timing"]
    return records, ids


class HistoryTests(unittest.TestCase):
    def test_replacements_and_disappearance(self):
        nodes = linear()
        key, content = "config/test.json", b"content\n"
        records = {k: {key: revision(51)} if revision(5) in v or k == revision(5) else {}
                   for k, v in nodes.items()}
        self.assertEqual(history.first(nodes, records, key), revision(5))
        inputs = {key: sha256(content).hexdigest()}
        with patch.object(history, "git", return_value=content):
            history.unchanged(nodes, records, revision(5), inputs)
            with self.assertRaisesRegex(ValueError, "input bytes"):
                history.unchanged(nodes, records, revision(5), {key: "bad"})
        for replace in ({}, {key: revision(62)}):
            broken = deepcopy(records)
            broken[revision(6)] = replace
            with self.assertRaises(ValueError):
                history.first(nodes, broken, key)
            with self.assertRaisesRegex(ValueError, "source changed"):
                history.unchanged(nodes, broken, revision(5), inputs)

    def test_no_linearization_of_independent_branches(self):
        a, b, c, d = (revision(i) for i in range(4))
        nodes = history.ancestry(f"{b} {a}\n{c} {a}\n{d} {b} {c}", a, d)
        history.later(nodes, a, d)
        history.later(nodes, b, d)
        history.later(nodes, c, d)
        with self.assertRaisesRegex(ValueError, "ordering"):
            history.later(nodes, b, c)
        fork = {k: {"doc": "ok"} if k != a else {} for k in nodes}
        with self.assertRaisesRegex(ValueError, "unrelated introduction"):
            history.first(nodes, fork, "doc")
        fork[c] = {}
        self.assertEqual(history.first(nodes, fork, "doc"), b)
        with self.assertRaisesRegex(ValueError, "unordered"):
            history.ancestry(f"{d} {b} {c}\n{b} {a}\n{c} {a}", a, d)

    def test_gates_cannot_be_coalesced_with_outcomes(self):
        nodes = linear()
        source = dict(pilot=revision(1), registration_source=revision(2), tested_source=revision(4))
        docs = dict(lock=history.REGISTRATION, ready=revision(5), seats=revision(6), queues=revision(7),
                    paid=revision(8), outcomes=revision(9), costs=revision(9), results=revision(10),
                    timing=revision(10), diagnostics=revision(11), opportunities=revision(11), extremes=revision(11))
        docs["reader-lock"] = docs["queues"]
        history.chronology(nodes, docs, source)
        for changed, same in (("ready", "seats"), ("seats", "queues"), ("reader-lock", "paid"),
                              ("queues", "paid"), ("paid", "outcomes"), ("results", "paid")):
            broken = {**docs, changed: docs[same]}
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "ordering"):
                history.chronology(nodes, broken, source)

    def test_record_chain_checks_cross_file_dependencies(self):
        records, ids = examples()
        history.chain(records, ids)
        for stage, key in (("outcomes", "previous"), ("paid", "previous"), ("ready", "registration"),
                           ("reader-lock", "seats"), ("results", "experiment"), ("opportunities", "timing"),
                           ("timing", "costs"), ("diagnostics", "results"), ("seats", "blocks")):
            with self.subTest(stage=stage, key=key), self.assertRaises(ValueError):
                edits = deepcopy(records)
                edits[stage][key] = []
                history.chain(edits, ids)
        reduced = {k: records[k] for k in ("lock", "ready", "seats")}
        history.chain(reduced, {k: ids[k] for k in reduced})

    def test_noncanonical_or_unsigned_record(self):
        body = dict(schema="quota-results/1")
        raw = history.encode(dict(body=body, sha256=history.sha(body)))+b"\n"
        self.assertEqual(history.validated("results", raw), (body, history.sha(body)))
        for data in (raw+b" ", raw.replace(b"{", b'{"x":1,"x":1,', 1),
                     raw.replace(b"results", b"mistake")):
            with self.assertRaises(ValueError):
                history.validated("results", data)


if __name__ == "__main__":
    unittest.main()
