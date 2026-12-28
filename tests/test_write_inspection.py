from collections import Counter
from unittest import TestCase

from tools.check_write_stress import sample
from tools.check_write_tables import compare
from tools.write_case_paths import conditional, schedule, LABELS


class Inspection(TestCase):
    def test_coverage_ids_do_not_use_observed_values(self):
        bins = Counter()
        for j in range(64*9):
            x, y = sample(j, 128, 2)
            self.assertEqual(sample(j, 128, 1), [x])
            self.assertEqual((y-x) % 128, 64)
            bins.update([x,y])
        self.assertEqual(bins, {i:9 for i in range(1,129)})
        with self.assertRaisesRegex(ValueError, "trial plan"):
            sample(0,128,3)

    def test_append_only_conditional_trial_numbers(self):
        for n in (1024,16384):
            ids = list(schedule({"repeats":n}))
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(ids[:4], [(name,129) for name in LABELS])
            for name in LABELS:
                self.assertEqual([i for key,i in ids if key==name], list(range(129,n+1,128)))

    def test_conditional_mean_and_monte_carlo_units(self):
        rows = [(1000,0,1000,0), (0,1000,0,1000), (1,1,0,0), (0,0,0,0)]
        result = conditional(rows,[1,8,None,None],1000)
        self.assertEqual(result["counts"], dict(positive_D=1,negative_D=1,zero_D=1,
                                                small_D=1,large=2,opposite=0,action=2))
        self.assertEqual(result["means"]["abs_E"],.5)
        self.assertEqual(result["means"]["abs_mean_E"],0)
        self.assertAlmostEqual(result["monte_carlo_se"]["E"]**2,1/6)
        self.assertAlmostEqual(result["monte_carlo_se"]["abs_E"]**2,1/12)
        self.assertEqual(conditional([(0,0,0,0)]*4,[None]*4,1)["monte_carlo_se"]["E"],0.)

    def test_result_table_tolerance_does_not_excuse_signs_or_percentage_units(self):
        self.assertEqual(compare("−0.535",-.00534676),1)
        self.assertEqual(compare("[0.408, 1.720]",[.004081,.017204]),2)
        self.assertEqual(compare("12",12),1)
        for text, value in [("+0.535",-.00534676),("0.535",.535),("−0.534",-.00534676),
                            ("11",12),("0",.000001),("<0.001",.0001)]:
            with self.assertRaises(ValueError):
                compare(text,value)
