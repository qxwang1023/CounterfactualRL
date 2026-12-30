"""Information boundary, exact arithmetic and the crossed audit design."""
import copy
from fractions import Fraction
import unittest
from unittest.mock import patch

from lab.storage import digest, read
from lab.world import ROOT
from tools import quota_blind as blind
from tools import quota_rank as rank
from tools import screen_rank as old
from tools.screen_seal import restore


def example(n=72, *, marked=False):
    rows = []
    for i in range(72):
        s = i % 9
        d = old.DENOMINATORS[s//3]
        rows.append(dict(map=s//3, step=old.CLOCKS[s % 3],
                         gap=0 if i < n else d//100,
                         choices=[[3, 2, 1, 2, 0]] if marked else []))
    return rows


def decide(rows, number=77):
    offer = blind.offer_packet(number, rows)
    allocation = rank.assign(offer)
    packet = blind.precision_packet(number, rows, allocation)
    return allocation, rank.rank(packet)


class BlindQuotas(unittest.TestCase):

    def test_frozen_development_coefficients(self):
        history = read(ROOT / "config/quota-development.json")["body"]
        model = history["model"]
        self.assertTrue(history["use_slope"])
        self.assertEqual(Fraction(model["slope"]), rank.SLOPE)
        self.assertEqual(tuple(map(Fraction, model["base"])), rank.BASE)
        self.assertEqual(tuple(map(Fraction, model["refreshed"])), rank.UPDATED)
        self.assertEqual(rank.CONTROL, "history_flag")
        self.assertEqual(rank.PRIMARY, "quota_p")
        self.assertEqual(len(set(rank.RULES)), 13)
        for s in range(9):
            for m in range(1, 9):
                offers = [rank.priority(s, m, j) for j in range(1, m+1)]
                self.assertEqual(sum(offers), m*rank.BASE[s])
                self.assertGreater(offers[-1], 0)
                self.assertEqual(sorted(set(offers), reverse=True), offers)

    def test_strict_pool_and_all_budget_boundaries(self):
        for n in [0, 1, 9, 10, 19, 20, 39, 40, 49, 50, 59, 60, 69, 70, 72]:
            rows = example(n)
            if n:
                rows[n-1]["gap"] = 1 - old.DENOMINATORS[rows[n-1]["map"]]//100
            a, d = decide(rows)
            for name in rank.RULES:
                self.assertEqual(len(d["orders"][name]), n)
                self.assertEqual(len(set(d["orders"][name])), n)
                for r in (2, 5, 10):
                    cutoff = n*r//100
                    self.assertEqual(a["seats"][str(r)], cutoff)
                    self.assertEqual(d["selected"][name][str(r)], d["orders"][name][:cutoff])
            self.assertFalse(d["probability"])

    def test_no_precise_calculation_at_allocation(self):
        rows = example(marked=True)
        for i in range(0, 72, 3):
            rows[i]["choices"] = [[1, 2, 1, 2, 1]]  # A real but harmless unequal menu
        other = copy.deepcopy(rows)
        for item in other:
            item["choices"][0][0] = 120
        p, q = (blind.offer_packet(123, group) for group in (rows, other))
        with patch.object(old, "split", side_effect=AssertionError), \
             patch.object(old, "count", side_effect=AssertionError):
            left = rank.assign(p)
            right = rank.assign(q)
        self.assertEqual(left, right)
        self.assertNotEqual(rank.rank(blind.precision_packet(123, rows, left))["probability"],
                            rank.rank(blind.precision_packet(123, other, right))["probability"])
        with patch.object(rank, "allocate", side_effect=AssertionError), \
             patch.object(rank, "priority", side_effect=AssertionError):
            rank.rank(blind.precision_packet(123, rows, left))

    def test_fine_order_can_swap_only_within_a_locked_cell(self):
        rows = example(marked=True)
        a = blind.offer_packet(31, rows)
        for i, row in enumerate(a["rows"]):
            row["choices"][0][0] = i+1
        allocation = rank.assign(a)
        perm = blind.lottery(31, "blind")
        real = [None]*72
        for i, j in enumerate(perm):
            real[j] = a["rows"][i]
        packet = blind.precision_packet(31, real, allocation)
        d = rank.rank(packet)
        codes = allocation["codes"]
        for rule, cheap in rank.REFINED.items():
            self.assertEqual([codes[i] for i in d["orders"][cheap]],
                             [codes[i] for i in d["orders"][rule]])
            self.assertNotEqual(d["orders"][cheap], d["orders"][rule])
            for rate, count in allocation["seats"].items():
                confirmed = rank.histogram(d["orders"][rule][:count], codes)
                self.assertEqual(confirmed, allocation["quotas"][cheap][rate])
        for group in range(9):
            per_scene = [i for i in d["orders"]["quota_p"] if codes[i]//2 == group]
            self.assertEqual(per_scene, sorted(per_scene, reverse=True))

    def test_history_zero_tier_is_one_lottery(self):
        rows = example()
        # Scene 3 has zero historical rate, but a positive refreshed rate.
        rows[3]["choices"] = [[9, 2, 1, 2, 0]]
        rows[27]["choices"] = [[9, 2, 1, 2, 0]]
        packet = dict(stage="assign", rows=rows, scenes=list(range(9)))
        value = rank.assign(packet)
        h = value["orders"]["history_flag"]
        self.assertEqual(h[:5], [27, 0, 1, 2, 3])
        self.assertEqual(value["orders"]["updated_flag"][:3], [27, 3, 0])
        self.assertEqual(value["orders"]["quota_flag"][:3], [27, 3, 0])
        for tag in ("history_flag", "updated_flag", "quota_flag"):
            self.assertEqual(sum(value["quotas"][tag]["5"]), 3)

    def test_all_scenes_scramble_but_equal_scores_hold_ticket_order(self):
        rows = example(marked=True)
        a, d = decide(rows, 17)
        self.assertEqual(d["orders"]["quota_p"], d["orders"]["quota_flag"])
        self.assertEqual(d["orders"]["history_p"], d["orders"]["history_flag"])
        scene = [c//2 for c in a["codes"]]
        self.assertEqual([scene[i] for i in d["orders"]["quota_p"]],
                         [scene[i] for i in d["orders"]["within"]])
        self.assertNotEqual(d["orders"]["quota_p"], d["orders"]["within"])
        self.assertNotEqual(blind.lottery(17, "blind"), blind.lottery(17, "random"))
        self.assertNotEqual(blind.lottery(17, "within"), blind.lottery(18, "within"))

    def test_malformed_evidence_and_hidden_fields(self):
        rows = example()
        for key in ("seed", "filename", "RR", "MR", "symmetric", "R", "first_action",
                    "first_greedy", "next_uniform", "slot", "is_explore", "truth"):
            packet = blind.offer_packet(20, rows)
            packet["rows"][2] = dict(packet["rows"][2], **{key: 1})
            with self.assertRaises(ValueError):
                rank.assign(packet)
        for bad in ([1, 2, 1, 2, True], [129, 2, 1, 2, 0], [0, 2, 1, 2, 0],
                    [2, 2, 1, 1, 0], [1, 2, 0, 2, 0], [1, 2, 1, 2, 0, 0]):
            packet = blind.offer_packet(21, rows)
            packet["rows"][27] = dict(packet["rows"][27], choices=[bad])
            with self.assertRaises(ValueError):
                rank.assign(packet)
        for field, bad in (("stage", "rank"), ("scenes", list(range(8))+[0]), ("rows", rows[:-1])):
            packet = blind.offer_packet(20, rows)
            packet[field] = bad
            with self.assertRaises(ValueError):
                rank.assign(packet)

    def test_quota_tampering(self):
        rows = example(marked=True)
        for flaw in ("codes", "orders", "seats", "quotas"):
            value = rank.assign(blind.offer_packet(0, rows))
            if flaw == "codes":
                value["codes"][0] ^= 1
            if flaw == "orders":
                value["orders"]["quota_flag"][0] = value["orders"]["quota_flag"][1]
            if flaw == "seats":
                value["seats"]["5"] += 1
            if flaw == "quotas":
                value["quotas"]["quota_flag"]["5"][0] += 1
            with self.assertRaises(ValueError):
                rank.rank(blind.precision_packet(0, rows, value))

    def test_historical_examples_recover_every_original_control(self):
        archive = read(ROOT / "config/screen-queues.json")["body"]["blocks"]
        for index in (0, 30, 162, 260, 263, 415, 508):
            rows = restore(archive[index]["inputs"], 128)
            a, d = decide(rows, index)
            offer = blind.offer_packet(index, rows)
            fine = blind.precision_packet(index, rows, a)
            blind.verify_decisions(index, rows, dict(packet=digest(offer), allocation=a),
                                   dict(packet=digest(fine), decision=d))
            for name, sequence in blind.selected(index, d).items():
                self.assertEqual(len(sequence), 3, name)

    def test_fresh_process_cannot_receive_extra_fields(self):
        rows = example(69, marked=True)
        offer = blind.offer_packet(123, rows)
        a, times = blind.run_worker(offer)
        self.assertEqual(a, rank.assign(offer))
        self.assertGreater(times["worker_seconds"], 0)
        second = blind.precision_packet(123, rows, a)
        d, times = blind.run_worker(second)
        self.assertEqual(d, rank.rank(second))
        self.assertGreater(times["exact_ns"], 0)
        with self.assertRaisesRegex(ValueError, "rejected"):
            blind.run_worker(dict(second, outcomes=[1]))
        with self.assertRaisesRegex(ValueError, "rejected"):
            blind.run_worker(dict(offer, source="case-000-9.json"))


if __name__ == "__main__":
    unittest.main()
