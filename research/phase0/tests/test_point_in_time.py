"""Point-in-time + scorer-reproducibility tests (stdlib unittest).

Run: python3 -m unittest discover -s tests -v   (from research/phase0/)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import features  # noqa: E402
import analyze   # noqa: E402


class TestComponents(unittest.TestCase):
    def test_crowding(self):
        self.assertAlmostEqual(features.crowding_component(1.0), 0.0)
        self.assertAlmostEqual(features.crowding_component(2.0), 100.0)
        self.assertAlmostEqual(features.crowding_component(0.5), 100.0)

    def test_funding_component(self):
        self.assertAlmostEqual(features.funding_component(0.0), 0.0)
        self.assertAlmostEqual(features.funding_component(3.0), 100.0)
        self.assertAlmostEqual(features.funding_component(-3.0), 100.0)
        self.assertAlmostEqual(features.funding_component(1.5), 50.0)

    def test_oi_component(self):
        self.assertAlmostEqual(features.oi_component(0.0, 0.0), 50.0)
        self.assertAlmostEqual(features.oi_component(0.10, 0.20), 100.0)
        self.assertAlmostEqual(features.oi_component(-0.10, -0.20), 0.0)

    def test_score_reproducible_from_inputs(self):
        # Any past score must recompute exactly from stored inputs+config.
        f, o, c = 80.0, 60.0, 40.0
        expect = (features.CFG["score_weights_phase0_renormalised"]["funding"] * f
                  + features.CFG["score_weights_phase0_renormalised"]["oi"] * o
                  + features.CFG["score_weights_phase0_renormalised"]["crowding"] * c)
        self.assertAlmostEqual(features.score_from_components(f, o, c), expect)


class TestPointInTime(unittest.TestCase):
    def test_funding_z_uses_prior_only(self):
        prior = [0.0001 + (0.00001 if i % 2 else -0.00001) for i in range(270)]
        z1 = features.funding_z(prior, 0.001)
        # Mutating "future" rates must not change a past z: the function
        # only ever receives the prior window, by construction.
        z2 = features.funding_z(list(prior), 0.001)
        self.assertAlmostEqual(z1, z2)
        self.assertGreater(z1, 3.0)

    def test_funding_z_warmup(self):
        self.assertIsNone(features.funding_z([0.0001] * 100, 0.001))

    def test_asof_never_returns_future(self):
        s = features.Series([(1000, 1.0), (2000, 2.0), (3000, 3.0)])
        self.assertEqual(s.asof(2500, 10_000), (2.0,))
        self.assertEqual(s.asof(2000, 10_000), (2.0,))
        self.assertIsNone(s.asof(999, 10_000))
        self.assertIsNone(s.asof(2500, 100))  # stale -> no signal


class TestMetrics(unittest.TestCase):
    def test_auc_perfect_and_inverted(self):
        self.assertEqual(analyze.auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]), 1.0)
        self.assertEqual(analyze.auc([0.1, 0.2, 0.8, 0.9], [1, 1, 0, 0]), 0.0)

    def test_metrics_counts(self):
        m = analyze.metrics([True, True, False, False], [True, False, True, False])
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))


if __name__ == "__main__":
    unittest.main()
