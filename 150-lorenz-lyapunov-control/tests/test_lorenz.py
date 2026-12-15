import unittest
from pathlib import Path

import numpy as np

from lorenz.model import (Config,analytical_lyapunov_derivative,controlled_rhs,
                          control_input,lyapunov,raw_control_lyapunov_derivative,
                          simulate,uncontrolled_rhs)


ROOT=Path(__file__).resolve().parents[1]


class LyapunovTests(unittest.TestCase):
    def test_analytical_derivative_matches_state_dot_product(self):
        cfg=Config()
        rng=np.random.default_rng(150)
        for state in rng.normal(size=(100,3))*10:
            expected=analytical_lyapunov_derivative(state,cfg)
            actual=raw_control_lyapunov_derivative(state,cfg)
            self.assertAlmostEqual(actual,expected,places=9)

    def test_derivative_is_strictly_negative_for_all_sampled_nonzero_states(self):
        cfg=Config()
        rng=np.random.default_rng(51)
        states=rng.normal(size=(1000,3))*20
        values=np.array([analytical_lyapunov_derivative(s,cfg) for s in states])
        self.assertTrue(np.all(values<0))
        self.assertEqual(analytical_lyapunov_derivative(np.zeros(3),cfg),0)

    def test_feedback_cancels_lorenz_cross_terms(self):
        cfg=Config();state=np.array([2.3,-1.7,4.2])
        controlled=controlled_rhs(state,cfg)
        uncontrolled=uncontrolled_rhs(state,cfg)
        self.assertAlmostEqual(controlled[0]-uncontrolled[0],control_input(state,cfg))

    def test_simulated_chaotic_state_converges_after_control_engages(self):
        from lorenz.model import load_scenario
        _,cfg=load_scenario(ROOT/"examples/lorenz.json")
        result=simulate(cfg);trace=result["trace"];active=trace[:,6]>.5
        self.assertGreater(result["summary"]["lyapunov_at_control_start"],100)
        self.assertLess(result["summary"]["final_state_norm"],1e-10)
        self.assertTrue(np.all(trace[active,7]<0))
        self.assertTrue(np.all(np.diff(trace[active,4])<=1e-10))

    def test_lyapunov_requires_finite_three_state_vector(self):
        with self.assertRaises(ValueError):lyapunov(np.array([1,2]))
        with self.assertRaises(ValueError):lyapunov(np.array([1,np.nan,2]))

    def test_invalid_time_or_lorenz_parameters_are_rejected(self):
        with self.assertRaises(ValueError):Config(dt_s=0)
        with self.assertRaises(ValueError):Config(control_start_s=30)


if __name__=="__main__":unittest.main()
