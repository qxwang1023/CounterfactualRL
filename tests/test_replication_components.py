"""Small integer and counter cases for the portable trace audit."""
from copy import deepcopy
import unittest

from lab.replication_data import CELLS, MARKS
from tools.replication_components import WORDS, compact, components, counts, decode


class PortableTrace(unittest.TestCase):
    def test_each_possible_pair_of_hybrid_sums(self):
        den = 3
        for a in range(2*den + 1):
            for b in range(2*den + 1):
                # Fixed totals are 3+2 on M experience and 1+0 on R.
                real = (5-b) + (a-1)
                model = (5-a) + (b-1)
                interaction = 2 * (5-a-b+1)
                self.assertEqual(components([3, 1, 2, 0], den, real, model, interaction), (12, 8))
                with self.assertRaisesRegex(ValueError, "hybrid"):
                    components([3, 1, 2, 0], den, real, model, interaction+1)
        with self.assertRaisesRegex(ValueError, "hybrid"):
            components([3, 1, 2, 0], den, 12, -4, 0)
        with self.assertRaisesRegex(ValueError, "partition"):
            components([3, 1, 2, 0], den, 8, 1, 0)

    def test_proposal_widths_and_rejection_conservation(self):
        counters = dict(behavior_menus=3, different_pool=2, early=1, skipped=2, overflow=1,
                        extra=1, m_words=6, width_1_1=1, width_1_2=1, width_3_2=1)
        row = [counters.get(k, 0) for k in WORDS]
        self.assertEqual(counts(row, 3), dict(counters, r_words=5, different_size=2, unaligned=2, ticks=3))
        for key, v in (("overflow", 0), ("skipped", 0), ("m_words", 4), ("width_2_2", 1),
                       ("early", 2), ("different_pool", 1), ("extra", -1), ("extra", True)):
            wrong = row[:]
            wrong[WORDS.index(key)] = v
            with self.subTest(k=key), self.assertRaises(ValueError):
                counts(wrong, 3)

    def fixture(self):
        # One time step left. Two columns have identical rows and differ by 1/3.
        state = [1, 2, "", False, "", 1, "live"]
        event = dict(first=[3 if k in ("buffer", "action") else None for k in MARKS],
                     ticket=[7, 8, *state[:-1], "N", "S", False])
        def clock(h):
            return dict(ticks=h, extra=0, skipped=0, m_words=2*h, r_words=2*h, width_1_1=h)
        top = dict(state=state, best={k: ["N" if k.endswith("M") else "S"] for k in CELLS},
                   term=800, reach=dict.fromkeys(CELLS, 1.))
        row = dict(key="short/1/1500", focus=128, unit=2400, online=800, error=800,
                   first_action=3, ticket=state, real_changes=2, model_changes=0, source_changes=0,
                   first_width=None, first_unaligned=None, real=800, model=0, interaction=0,
                   state_count=1, absolute=800, leading=top, leading_is_source=True, leading_is_start=True,
                   word_counts=clock(128), full_words=clock(512))
        return event, row, state

    def test_exact_round_trip(self):
        event, row, start = self.fixture()
        self.assertEqual(decode(row["key"], compact(row), event, [300, 100, 300, 100], start), row)

    def test_cancellation_and_impossible_leading_terms(self):
        event, row, start = self.fixture()
        row.update(state_count=2, absolute=1200)
        row["leading"]["term"] = 1000  # Contributions of +1000 and -200.
        def inspect(candidate):
            return decode(row["key"], compact(candidate), event, [300, 100, 300, 100], start)
        self.assertEqual(inspect(row), row)
        for change in (dict(state_count=0), dict(absolute=1201), dict(absolute=400),
                       dict(leading=None), dict(model_changes=1), dict(real_changes=127),
                       dict(first_unaligned=5), dict(real=798, model=2)):
            wrong = dict(row, **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                inspect(wrong)
        for term in (-1000, 500, 1201):
            other = deepcopy(row)
            other["leading"]["term"] = term
            with self.assertRaises(ValueError):
                inspect(other)


if __name__ == "__main__":
    unittest.main()
