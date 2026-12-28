"""Negative tests for the independent local-record and CSV checker."""
from copy import deepcopy
import unittest

from tools.audit_replication import check_csv_row, first_columns


class IndependentDetail(unittest.TestCase):
    def test_raw_columns_and_individually_corrupted_fields(self):
        first = ("greedy", "action", "source")
        event = dict(y=[[.5, .5, .25, .25], [.75, .25, .75, .25]], first=[0, 1, None])
        row = dict(seed="71", map="short", t="1500", h="16",
                   MM=".75", MR=".25", RM=".75", RR=".25",
                   D=".5", FM="0", FR="0", F="0", E=".5", EM=".5", ER=".5",
                   abs_EM=".5", abs_ER=".5", abs_E=".5", large="1", screen="miss",
                   screen_M="miss", screen_R="miss", first_greedy="0", first_action="1", first_source="")
        check_csv_row(row, event, first)
        for field in list(row)[4:]:
            with self.subTest(column=field), self.assertRaises(ValueError):
                check_csv_row(dict(row, **{field:"2"}), event, first)
        with self.assertRaisesRegex(ValueError, "columns"):
            check_csv_row(dict(row, extra="0"), event, first)
        for field in ("first_action", "E", "large"):
            damaged = dict(row)
            del damaged[field]
            with self.subTest(missing=field), self.assertRaisesRegex(ValueError, "columns"):
                check_csv_row(damaged, event, first)

    def test_first_update_best_sets_and_divergence(self):
        source = dict(original=[None,"W"], proposed=[None,"N"],
                      before=dict(W=.5,N=.5,S=.25), M=dict(W=.5,N=.75,S=.25),
                      R=dict(W=0.,N=.5,S=.25))
        event = dict(source=source, first=dict(action=12), t=1500,
                     decision=dict(state=[2,3,"",False,"",6,"live"], M="N", R="W", h=12, real=1512))
        observed = dict(q=[.5,0.,.5,.75,["N","W"],["N"],["N"]], decision=[2,3,6,"N","W"])
        first_columns(event, observed)
        for key in ("h", "real", "M"):
            wrong = deepcopy(event)
            wrong["decision"][key] = "W"
            with self.assertRaisesRegex(ValueError, "clock"):
                first_columns(wrong, observed)
        observed["q"][4].pop()
        with self.assertRaisesRegex(ValueError, "first Q"):
            first_columns(event, observed)
        source["M"]["S"] = .125
        with self.assertRaisesRegex(ValueError, "unchanged"):
            first_columns(event, observed)


if __name__ == "__main__":
    unittest.main()
