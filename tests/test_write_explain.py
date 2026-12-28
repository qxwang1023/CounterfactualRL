"""Check the two descriptive identities on small exact examples."""
from fractions import Fraction
from unittest import TestCase

from tools.write_explain import components, hybrid_terms, integrate, state_terms
from tools.write_reference import Discrete, ORDER, Table


def choose(g, letter):
    table = Table(g)
    for s in g.layers:
        table.values[s] = [float(a == letter) for a in g.options[s]]
    return table


class DiagnosticTests(TestCase):
    def test_occupancy_difference_with_early_arrivals(self):
        for limit in (2, 3, 4):
            g = Discrete(dict(grid=["S.G"], limit=limit, target="A"))
            a, b = choose(g, "E"), choose(g, "WAIT")
            p, q = integrate(g, a), integrate(g, b)
            self.assertEqual(p.success[0], g.success(a))
            self.assertEqual(q.success[0], g.success(b))
            delta = components(g, p, q)
            opposite = components(g, q, p)
            self.assertEqual(delta, {i: -v for i, v in opposite.items()})
            self.assertEqual(sum(delta.values()), 2*(g.success(a)-g.success(b)))
            self.assertEqual(components(g, q, q), {})

    def test_hybrid_and_state_diagnostics_reconstruct_the_same_gap(self):
        g = Discrete(dict(grid=["SG"], limit=1, target="A"))
        win, wait = choose(g, "E"), choose(g, "WAIT")
        q = {k: win if k[1] == "M" else wait for k in ORDER}
        policy = {k: integrate(g, table) for k, table in q.items()}
        actual = state_terms(g, q, policy)
        self.assertEqual(actual["count"], 1)
        self.assertEqual(Fraction(actual["total"], 4*g.denom), Fraction(98, 100))
        for source in ("real", "model"):
            selector = 1 if source == "real" else 2
            mixed = {k: win if k[selector] == "M" else wait for k in ("MMR", "MRM", "RMR", "RRM")}
            parts = hybrid_terms(g, policy, mixed)
            self.assertEqual(parts["total"], actual["total"])
            self.assertEqual(parts[source], actual["total"])
            self.assertEqual(parts["interaction"], 0)
