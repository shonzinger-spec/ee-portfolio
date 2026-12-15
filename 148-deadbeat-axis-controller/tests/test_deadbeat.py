import unittest
from pathlib import Path

import numpy as np

from deadbeat.model import (Config,controller_command,deadbeat_gains,load_scenario,
                            simulate,state_matrices)


ROOT=Path(__file__).resolve().parents[1]


class DeadbeatTests(unittest.TestCase):
    def test_closed_loop_state_matrix_is_nilpotent_in_two_steps(self):
        cfg=Config();A,B=state_matrices(cfg);K=deadbeat_gains(cfg)
        closed=A-B@K.reshape(1,2)
        np.testing.assert_allclose(closed@closed,np.zeros((2,2)),atol=1e-11)

    def test_dac_aligned_unsaturated_step_reaches_target_in_two_updates(self):
        cfg=Config();a=1023/cfg.dac_limit_counts*cfg.acceleration_limit
        target=a*cfg.sample_time_s**2
        x=np.zeros(2)
        for _ in range(2):
            result=controller_command(target,x,cfg)
            self.assertFalse(result["saturated"])
            A,B=state_matrices(cfg);x=A@x+B[:,0]*result["applied_acceleration"]
        self.assertAlmostEqual(x[0],target,places=11)
        self.assertAlmostEqual(x[1],0,places=11)

    def test_dac_limit_is_hard_and_counts_are_signed_in_range(self):
        cfg=Config()
        positive=controller_command(1.0,np.zeros(2),cfg)
        negative=controller_command(-1.0,np.zeros(2),cfg)
        self.assertEqual(positive["dac_counts"],cfg.dac_limit_counts)
        self.assertEqual(negative["dac_counts"],-cfg.dac_limit_counts)
        self.assertTrue(positive["saturated"] and negative["saturated"])

    def test_saturated_trajectory_remains_finite_and_bounded(self):
        _,cfg,segments=load_scenario(ROOT/"examples/axis.json")
        result=simulate(cfg,segments);trace=result["trace"]
        self.assertTrue(np.isfinite(trace).all())
        self.assertTrue(np.all(np.abs(trace[:,6])<=cfg.dac_limit_counts))
        self.assertGreater(result["summary"]["saturated_sample_count"],0)

    def test_rejects_invalid_dac_resolution_and_nonincreasing_segments(self):
        with self.assertRaises(ValueError):Config(dac_bits=1)
        with self.assertRaises(ValueError):
            simulate(Config(),[{"start_s":0,"position_ref_m":0.1},
                               {"start_s":0,"position_ref_m":0.2}])


if __name__=="__main__":unittest.main()
