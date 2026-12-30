"""No training and no private files required for the implementation checks."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from lab.storage import digest
from tools import check_quota_registration as reader, quota_ready as ready


class ImplementationRegistration(unittest.TestCase):

    def test_pre_observation_files_have_unique_keys(self):
        names = ("development-plan", "development", "sizing", "plan", "lock",
                 "supplement", "verification", "robustness", "opportunity-plan")
        for name in names:
            with self.subTest(name=name):
                self.assertIsInstance(reader.load("quota-" + name), dict)
        ready.supplements()
        for bad in ('{"timing": "before", "timing": {}}',
                    '{"outer": [{"a": true, "\\u0061": true}]}'):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                json.loads(bad, object_pairs_hook=reader.unique)

    def test_supplement_fields_cannot_silently_change_the_question(self):
        for path, value in (
                (("specified",), "after collecting the study"),
                (("conditional_tickets", "pair"), ["quota_p", "updated_flag"]),
                (("conditional_tickets", "budget_percent"), 10),
                (("timing",), {"scope": "only measured cases"}),
                (("parent",), digest("different cohort"))):
            supplemental = reader.load("quota-supplement")
            target = supplemental
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(field=path), patch.object(
                    ready, "strict_config", side_effect=[supplemental, reader.load("quota-verification"),
                                                         reader.load("quota-robustness"),
                                                         reader.load("quota-opportunity-plan")]):
                with self.assertRaisesRegex(ValueError, "specification"):
                    ready.supplements()

    def test_complete_independent_engineering_proof_required(self):
        token = {"science": {k: digest([k, "test"]) for k in ready.unit.PHASES}}
        summary = dict(blocks=4, seeds=32, positions=288, endpoints=1152, ordered=digest("strict order"),
                       scientific={k: token["science"][k] for k in ready.COLD_PHASES})
        ready.verify_cold(token, summary)
        for field, replacement in (("blocks", 4.), ("seeds", 31), ("positions", 287), ("endpoints", 1151),
                                    ("ordered", ""), ("scientific", token["science"])):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "reconstruction"):
                ready.verify_cold(token, {**summary, field: replacement})
        for stage in ready.COLD_PHASES:
            change = deepcopy(summary)
            change["scientific"][stage] = digest("different result")
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, "reconstruction"):
                ready.verify_cold(token, change)

    def test_preflight_covers_recovery_integration_and_full_engineering_panel(self):
        names = ("privacy", "recovery", "integration", "engineering", "cold", "regression")
        for absent in names:
            with self.subTest(absent=absent), self.assertRaisesRegex(ValueError, "coverage"):
                ready.validate({k: {} for k in names if k != absent})


if __name__ == "__main__":
    unittest.main()
