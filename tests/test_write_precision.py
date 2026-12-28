"""Exact decimal TD updates on fixed experience, distinct from frozen-policy arithmetic."""
from fractions import Fraction
from random import Random
from types import SimpleNamespace
from unittest import TestCase

from lab.storage import read
from lab.world import ROOT
from tools.check_write_precision import Rational, Contrast, effect, audit, summarize
from tools.write_reference import Table, Discrete
from tools.write_runtime import Guard


class RationalReplay(TestCase):
    def test_percentage_rewards_and_discount_in_a_two_move_world(self):
        graph = Discrete({"grid":["S.G"],"limit":2,"target":"A"})
        first = graph.rows[0]["E"]
        goal = graph.rows[first.dst]["E"]
        q = Rational(graph)
        q.values[goal.dst] = (Fraction(99),)  # no terminal bootstrap even with data
        self.assertEqual(q.update(goal)[1],Fraction("0.4455"))
        self.assertEqual(q.update(first)[1],Fraction("0.18996075"))
        before = q.copy()
        q.update(first)
        self.assertNotEqual(q.values[0],before.values[0])
        self.assertEqual(before.best(0),("E",))

    def test_formula_agrees_with_direct_fraction_residuals(self):
        g = Discrete(read(ROOT/"config/maps.json")["long"])
        rng = Random(11)
        exact, expected = Rational(g),{}
        for _ in range(3000):
            src = rng.choice(g.layers)
            action = rng.choice(g.options[src])
            e = g.rows[src][action]
            row = expected.setdefault(src,dict.fromkeys(g.options[src],Fraction(0)))
            reward = Fraction(str(e.reward))
            value = max(expected[e.dst].values()) if e.dst in expected and g.is_live[e.dst] else Fraction()
            target = reward+Fraction(97,100)*value
            row[action] += Fraction(9,20)*(target-row[action])
            self.assertEqual(exact.update(e)[1],row[action])

    def test_first_unsupported_decision_and_exploration(self):
        g = Discrete({"grid":["S.G"],"limit":2,"target":"A"})
        pair = Contrast(Rational(g),Table(g))
        pair.shadow.values[0] = (Fraction(-1,10**25),Fraction(0))
        record = SimpleNamespace(real=g.rows[0]["E"],n=1,best=g.options[0],options=g.options[0],
                                 draws=(0.,.1))
        pair.decision(record)
        self.assertIsNone(pair.first_action)
        record.draws=(.9,.1)
        pair.decision(record)
        self.assertEqual(pair.changed,1)
        self.assertEqual(pair.first_action["exact"],"WAIT")

    def test_exact_thresholds_and_full_development_grid(self):
        self.assertEqual(effect([5,0,5,0],200)["large"],True)
        self.assertEqual(effect([1,1,0,0],200)["direction"],[2,2,0])
        p=read(ROOT/"config/write-plan.json")
        job={"map":"short","seed":23}
        g=Discrete(read(ROOT/"config/maps.json")["short"])
        result=audit(g,job,p,Guard())
        totals=summarize([(job,result)],p)
        self.assertEqual(totals["anchors"]["decisions"],6000)
        self.assertEqual(totals["shadow"]["writes"],4*1025*3)
        self.assertEqual(totals["horizons"]["128"]["positions"],3)
        for e in result["events"]:
            self.assertEqual(e["points"][0]["rational"][0],e["points"][0]["rational"][1])
            self.assertEqual(e["points"][0]["rational"][2],e["points"][0]["rational"][3])
