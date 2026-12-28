"""Small, fully specified controls for the portable paid-write evidence."""
from __future__ import annotations

import csv
import io
from collections import Counter
from copy import deepcopy
from itertools import permutations, product
from math import comb
import unittest

from lab.inspection import expected_hits, inspect_one, schedule_review
from lab.replication_data import (MARKS, identify, opening, positions, validate_grid)
from lab.replication_tables import (anchor_table, dense_table, finite_pairings, future_table, horizon_check,
                                    main_table, paired_trials, re_pair, recoveries)
from lab.storage import digest
from lab.write_fork import inserted_at
from tools import audit_replication as audit
from tools.replication_engine import decode_path, encode_path
from tools.replication_summary import csv_data, integer_check


def guard():
    pass


class FinitePairingTests(unittest.TestCase):
    def check_all(self, a, b, unit):
        outcomes = set()
        for order in permutations(b):
            gaps = [abs(i-j) for i,j in zip(a,order,strict=True)]
            outcomes.add((sum(gaps),sum(x*20>=unit for x in gaps)))
        losses, hits = zip(*outcomes)
        expected = min(losses),max(losses),min(hits),max(hits)
        actual = audit.assignment_limits([[x,y,0,0] for x,y in zip(a,b,strict=True)],unit)
        self.assertEqual(expected,actual)
        v = finite_pairings(a,b,unit)
        n = len(a)
        self.assertEqual([v[k] for k in ("min_abs","max_abs","min_tail","max_tail")],
                         [min(losses)/(n*unit),max(losses)/(n*unit),min(hits)/n,max(hits)/n])
        self.assertEqual((v["variable_abs"],v["variable_tail"]),
                         (int(min(losses)<max(losses)),int(min(hits)<max(hits))))

    def test_all_three_by_three_costs_with_ties(self):
        for values in product((0,1,2),repeat=6):
            self.check_all(values[:3],values[3:],20)

    def test_eight_by_eight_against_each_permutation(self):
        self.check_all([19,1,13,0,2,5,0,7],[16,1,1,2,3,11,9,5],40)

    def test_five_point_count_can_change_at_constant_absolute_cost(self):
        v = finite_pairings([0,1],[1,2],20)
        self.assertEqual([v["min_abs"],v["max_abs"]],[.05,.05])
        self.assertEqual([v["min_tail"],v["max_tail"]],[.5,1.])
        with self.assertRaisesRegex(ValueError,"column totals"):
            finite_pairings([1],[1,2],20)


def setup():
    """Two seeds, both with a primary tail, just one hidden spike and one open spell."""
    p, _, _, _ = opening()
    p["bootstrap"]["draws"] = 100
    seeds = [70, 80]
    grid, dense, proof = {}, {}, {}
    den = {m: 100 for m in p["maps"]}
    for key in positions(p, seeds):
        _, _, t = identify(key)
        rows = [[0]*4 for _ in range(513)]
        if key == "short/70/1500":
            rows[128] = [75, 25, 75, 25]  # D = +1/2, F = 0
            rows[512] = [25, 75, 25, 75]
        if key == "medium/80/3000":
            rows[128] = [25, 75, 25, 75]  # D = -1/2, F = 0
        if key == "long/80/4500":
            rows[171] = [50, 0, 50, 0]
            rows[172] = [10, 0, 0, 0]  # exactly five points
        action = any(any(row) for row in rows)
        first = dict.fromkeys(MARKS)
        if action:
            first.update(greedy=0, at_decision=2, action=2, buffer=2, visit=3)
        grid[key] = dict(y=[[v/100 for v in rows[h]] for h in p["horizons"]],
                         ticket=[0, inserted_at(t, 0), 0, 0, False, False, False, 6, "A", "B", False],
                         q=[0, .2, .3, .5, ["B"], ["B"], ["A"]],
                         decision=[1, 1, 6, "A", "B"] if action else None,
                         first=list(first.values()))
        dense[key] = dict(whole=encode_path(rows, 100), sha256=digest(rows),
                          state=dict(split=2 if action else None, rejoin=4 if action else None,
                                     departures=int(action)))
        proof[key] = rows[128]
    return p, seeds, grid, dense, proof, den


class PortableTables(unittest.TestCase):
    def test_exact_audit_of_opposing_tail_events(self):
        p, seeds, grid, _, proof, den = setup()
        validate_grid(grid, p, seeds)
        main, totals = main_table(grid, p, seeds, guard)
        exact = integer_check(grid, proof, p, den, seeds, guard)
        reported = dict(current=main, exact=exact)
        result = audit.primary(grid, proof, seeds, den, reported, full=False)
        self.assertEqual(result["means"]["E"], 0)
        self.assertAlmostEqual(result["means"]["abs_E"], 1/18)
        self.assertEqual(result["largest"], "short/70/1500")
        self.assertEqual(main["examples"]["blind"], result["largest"])
        self.assertEqual(main["examples"]["miss"], result["largest"])
        self.assertIsNone(main["examples"]["reversal"])
        self.assertEqual(exact["tail"], 2)
        self.assertEqual(exact["missed"], 2)
        self.assertEqual([r["E"] for s, r in totals["128"]], [1/18, -1/18])
        row = main["tables"]["128"]
        self.assertEqual(row["intervals"]["abs_E"]["ci"], [1/18, 1/18])
        self.assertEqual(row["influence"]["share"], .5)
        self.assertEqual(row["tail_seeds"], 2)
        data = list(csv.DictReader(io.StringIO(csv_data(grid, p, seeds).decode())))
        self.assertEqual(len(data), 72)
        self.assertEqual([r["E"] for r in data if r["h"] == "128" and r["large"] == "1"],
                         ["0.5", "-0.5"])
        row["overall"]["screening"]["F"]["miss"] = 0
        with self.assertRaisesRegex(ValueError, "screening F"):
            audit.primary(grid, proof, seeds, den, reported, full=False)

    def test_bad_fields_and_missing_data_do_not_mean_zero(self):
        p, seeds, grid, dense, proof, den = setup()
        k = "short/70/1500"
        for name, i, value in [("y", 0, [1., 0., .5, .5]), ("ticket", 1, 7),
                               ("ticket", -2, "A"), ("q", 0, float("inf")),
                               ("first", 0, 3), ("first", 2, None),
                               ("y", 3, [0., 1.01, 0., 1.])]:
            with self.subTest(name=name, i=i):
                wrong = deepcopy(grid)
                wrong[k][name][i] = value
                with self.assertRaises(ValueError):
                    validate_grid(wrong, p, seeds)
        proof[k][0] = 76
        with self.assertRaisesRegex(ValueError, "integer comparison"):
            integer_check(grid, proof, p, den, seeds, guard)
        dense[k]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "digest"):
            dense_table(dense, grid, p, seeds, guard, decode_path, den)
        del dense[k]
        with self.assertRaisesRegex(ValueError, "cohort"):
            dense_table(dense, grid, p, seeds, guard, decode_path, den)
        del grid[k]
        with self.assertRaisesRegex(ValueError, "coverage"):
            validate_grid(grid, p, seeds)

    def test_complete_steps_occurrences_and_right_censoring(self):
        p, seeds, grid, dense, proof, den = setup()
        table, details = dense_table(dense, grid, p, seeds, guard, decode_path, den)
        result = audit.temporal(dense, grid, proof, seeds, den, table)
        for k, answer in dict(n=18, ever=3, caught=2, missed=1, censored=1, steps_above=5,
                              spells_caught=3, spells_missed=1, multi=1).items():
            self.assertEqual(result[k], answer)
        overall = table["overall"]
        self.assertEqual(table["examples"]["hidden"], "long/80/4500")
        self.assertEqual(table["peak_h"]["long/80/4500"], 171)
        self.assertEqual(overall["completed"]["n"], 3)
        self.assertEqual(overall["duration"]["mean"], 1.25)
        self.assertEqual(overall["duration_bounds"]["2"], dict(n=4,known=1,possible=2))
        self.assertEqual(overall["duration_bounds"]["16"], dict(n=4,known=0,possible=1))
        self.assertEqual(overall["capture"], 2/3)
        self.assertEqual(overall["missed_steps"]["mean"], 2)
        self.assertEqual(table["recovery"]["first_large_ended"], 3)
        self.assertEqual(table["recovery"]["first_large_after_rejoin"], 3)
        idle = [x for x in details.values() if not x["high"]]
        self.assertIsNone(horizon_check(idle, p)["capture"])
        self.assertEqual(recoveries(idle)["state_duration"], {"n": 0})
        dense["short/70/1500"]["state"]["split"] = 3
        with self.assertRaisesRegex(ValueError, "state onset"):
            dense_table(dense, grid, p, seeds, guard, decode_path, den)

    def test_sampling_without_replacement_counts_events_once(self):
        p, seeds, _, dense, _, den = setup()
        report = schedule_review(dense, seeds, den, p, guard, decode_path)
        self.assertEqual([report[k] for k in ("fixed_only", "even_only", "both", "neither")],
                         [1, 1, 1, 0])
        self.assertEqual(report["grids"]["registered"]["missed"], 1)
        self.assertEqual(report["grids"]["stride_1"]["missed"], 0)
        self.assertEqual(report["misses"]["late_only"], 1)
        self.assertEqual(report["profile"]["around"]["010"], 2)
        self.assertEqual(report["profile"]["first_missed"], [0,0,1])
        self.assertEqual(report["profile"]["checks"]["512"], dict(total=1,first=0,only=0))
        self.assertEqual(report["profile"]["checks"]["128"], dict(total=2,first=2,only=1))
        self.assertEqual(report["profile"]["returned_to_zero"],3)
        self.assertEqual(report["profile"]["recurred_after_zero"],1)
        self.assertEqual(expected_hits([]), 0)
        self.assertEqual(expected_hits([512]), comb(511, 2))
        self.assertEqual(expected_hits([16]), 510)
        self.assertEqual(expected_hits([171, 172]), 510+509)
        with self.assertRaisesRegex(ValueError,"duplicate"):
            expected_hits([16,16])
        self.assertAlmostEqual(report["expected"], 1+(510+510+509)/comb(511, 2))
        gaps = [0]*513
        gaps[251:267] = [5]*16
        plan = inspect_one(gaps, 100)
        self.assertTrue(plan["schedules"]["stride_16"]["caught"])
        self.assertFalse(plan["schedules"]["registered"]["caught"])
        with self.assertRaises(ValueError):
            inspect_one(gaps[1:], 100)

    def test_paired_and_unpaired_can_change_absolute_error_alone(self):
        same = [[0, 0, 0, 0], [100, 100, 100, 100]]
        result = re_pair(same, 100)
        self.assertEqual([result[k] for k in ("E", "abs_E", "unpaired", "large_unpaired",
                                              "covariance")], [0., 0., 1., 1., .5])
        reverse = [[0, 100, 0, 100], [100, 0, 100, 0]]
        other = re_pair(reverse, 100)
        self.assertEqual([other[k] for k in ("E", "abs_E", "unpaired", "large", "covariance")],
                         [0., 1., 0., 1., -.5])
        with self.assertRaises(ValueError):
            re_pair(same[:1], 100)
        event = dict(rows=[same[0]+[100, 100], same[1]+[0, 0]],
                     actions=[[None, 4], [None, 7]], first=9001)
        p, seeds, grid, _, _, den = setup()
        table, _ = future_table({k: event for k in grid}, grid, p, seeds, guard, den, 2, 9001)
        self.assertEqual(table["matched"], 36)
        self.assertEqual(table["counts"]["one"], 36)
        self.assertEqual(table["counts"]["reverse_large"], 36)
        self.assertEqual(table["seeds"], 2)
        self.assertEqual(table["intervals"]["independent_delta"]["ci"], [1, 1])
        with self.assertRaises(ValueError):
            paired_trials(event, 100, 2, 1)
        event["actions"][0][1] = None
        with self.assertRaisesRegex(ValueError, "gap without action"):
            paired_trials(event, 100, 2, 9001)

    def test_proportions_resample_whole_seeds_and_drop_only_empty_denominators(self):
        p, seeds, grid, dense, proof, den = setup()
        table, _ = dense_table(dense, grid, p, seeds, guard, decode_path, den)
        result = audit.temporal(dense, grid, proof, seeds[::-1], den, table, draws=100)
        self.assertEqual(result["intervals"]["capture"], dict(defined=100, ci=[.5, 1.]))
        self.assertEqual(result["intervals"]["loss"]["ci"], [0., 1/18])
        table["intervals"]["capture"]["defined"] -= 1
        with self.assertRaisesRegex(ValueError, "timing interval coverage"):
            audit.temporal(dense, grid, proof, seeds, den, table, draws=100)

        counts = [(0, 0, 0), (3, 1, 0)]
        row = audit.timing_draws(counts, 100, 100)
        self.assertTrue(0 < row["capture"]["defined"] < 100)
        self.assertEqual(row["capture"]["ci"], [1/3, 1/3])
        self.assertEqual(row["missed"]["defined"], 100)
        empty = audit.timing_draws([(0, 0, 0)]*2, 100, 100)
        self.assertEqual(empty["capture"], dict(defined=0, ci=None))
        self.assertEqual(empty["loss"]["ci"], [0., 0.])
        self.assertEqual(audit.bounds([1], 8), [.125, .125])
        with self.assertRaisesRegex(ValueError, "seed totals"):
            audit.timing_draws([(2, 3, 0), (0, 0, 0)], 100, 100)

    def test_change_of_sampling_anchor_has_a_fixed_origin(self):
        p, seeds, grid, _, _, _ = setup()
        anchors = {k: dict(y=deepcopy(v["y"]), same_tapes=True) for k, v in grid.items()}
        k = "short/70/1500"
        anchors[k].update(same_tapes=False)
        anchors[k]["y"][2] = [.5]*4
        a = anchor_table(anchors, grid, p, seeds, guard)
        self.assertEqual(a["changed_tapes"], 1)
        self.assertEqual(audit.compare_anchor(grid, anchors, seeds, a),
                         dict(n=18,changed_tapes=1))
        at = a["tables"]["128"]
        self.assertAlmostEqual(at["delta"], -.5/18)
        self.assertEqual([at[x] for x in ("lost", "gained", "changed")], [1, 0, 1])
        anchors[k]["y"][0] = [.25]*4
        with self.assertRaisesRegex(ValueError, "first write"):
            anchor_table(anchors, grid, p, seeds, guard)

    def test_independent_future_counts_survive_exact_ties(self):
        p, seeds, grid, _, _, den = setup()
        record = dict(first=9001,rows=[[25,25,25,25,0,0],[10,30,10,30,50,50]]*4,
                      actions=[[None,42],[11,11]]*4)
        events = {k:deepcopy(record) for k in grid}
        report, _ = future_table(events,grid,p,seeds,guard,den,8,9001)
        checked = audit.compare_futures(events,seeds,den,report)
        self.assertEqual(checked["matched"],144)
        self.assertEqual(checked["counts"]["large"],72)
        events["long/80/4500"]["actions"][0][1] = None
        with self.assertRaisesRegex(ValueError,"action"):
            audit.compare_futures(events,seeds,den,report)

    def test_audit_uses_exact_cutpoints_and_order_statistics(self):
        table = Counter()
        for d, f in ((10, 0), (-2, 2), (1, 1), (0, 2), (-2, -2)):
            audit.classify(d, f, 200, table)
        self.assertEqual([table[k] for k in ("online", "fixed", "eligible", "online_tail",
                                             "missed_tail", "reversal", "false_alarm")],
                         [3, 3, 2, 1, 1, 1, 1])
        self.assertEqual(audit.bounds([200, 0], 200), [.025, .975])
        self.assertEqual(audit.bounds(list(range(41)), 40), [.025, .975])
        with self.assertRaisesRegex(ValueError, "trajectory length"):
            audit.trajectory(encode_path([[0]*4]*512, 100), 100)
        with self.assertRaisesRegex(ValueError, "above one"):
            audit.trajectory(encode_path([[101]*4]*513, 100), 100)

    def test_numerical_precision_uses_binomial_ranks_only(self):
        n = 240
        lower, upper = audit.rank_window(n)
        a, b = lower
        self.assertEqual(upper, (n+1-b,n+1-a))
        mass = [comb(n,k)*39**(n-k) for k in range(n+1)]
        self.assertEqual(sum(mass),40**n)
        self.assertLessEqual(80*sum(mass[:a]),40**n)
        self.assertGreater(80*sum(mass[:a+1]),40**n)
        self.assertLessEqual(80*sum(mass[b:]),40**n)
        self.assertGreater(80*sum(mass[b-1:]),40**n)
        with self.assertRaisesRegex(ValueError,"too few"):
            audit.rank_window(10)


if __name__ == "__main__":
    unittest.main()
