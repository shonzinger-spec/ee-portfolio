import unittest
from pathlib import Path

import numpy as np

from gainpid.model import (Config,PID,actuator_time_constant,build_schedule,
                           flow_time_constant,interpolate_schedule,
                           inverse_steady_flow,load_scenario,simulate,
                           steady_flow,zero_time_constant)


ROOT=Path(__file__).resolve().parents[1]


class GainScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name,cls.cfg,cls.segments,cls.disturbances=load_scenario(ROOT/"examples/pump.json")
        cls.schedule=build_schedule(cls.cfg)

    def test_feedforward_inverse_recovers_virtual_steady_flow(self):
        for u in np.linspace(.05,.95,9):
            self.assertAlmostEqual(inverse_steady_flow(steady_flow(u)),u,places=12)

    def test_gain_schedule_interpolates_and_changes_pid_gains(self):
        low=interpolate_schedule(self.schedule,self.cfg.reference_min)
        high=interpolate_schedule(self.schedule,self.cfg.reference_max)
        mid=interpolate_schedule(self.schedule,(self.cfg.reference_min+self.cfg.reference_max)/2)
        self.assertNotAlmostEqual(low[0],high[0],places=6)
        self.assertGreater(mid[0],min(low[0],high[0]))
        self.assertLess(mid[0],max(low[0],high[0]))
        with self.assertRaises(ValueError):
            interpolate_schedule(self.schedule,self.cfg.reference_max+.1)

    def test_operating_point_changes_gain_poles_and_zero_proxy(self):
        low,high=0.0,1.0
        self.assertNotEqual(actuator_time_constant(low),actuator_time_constant(high))
        self.assertNotEqual(flow_time_constant(low),flow_time_constant(high))
        self.assertNotEqual(zero_time_constant(low),zero_time_constant(high))

    def test_pid_command_is_bounded_during_large_persistent_error(self):
        pid=PID(self.cfg,self.schedule)
        outputs=[pid.step(self.cfg.reference_max,-20,.002) for _ in range(1000)]
        self.assertTrue(all(0<=o["command"]<=1 for o in outputs))
        self.assertTrue(np.isfinite([o["integral"] for o in outputs]).all())
        self.assertLess(abs(pid.integral),100)

    def test_scheduled_case_reduces_peak_error_and_saturation_but_reports_rmse_tradeoff(self):
        scheduled=simulate(self.cfg,self.segments,self.disturbances)
        mid=(self.cfg.reference_min+self.cfg.reference_max)/2
        fixed=interpolate_schedule(self.schedule,mid)[:3]
        baseline=simulate(self.cfg,self.segments,self.disturbances,fixed_gains=fixed)
        self.assertLess(scheduled["metrics"]["peak_abs_error"],baseline["metrics"]["peak_abs_error"])
        self.assertLess(scheduled["metrics"]["command_saturation_fraction"],
                        baseline["metrics"]["command_saturation_fraction"])
        self.assertGreater(scheduled["metrics"]["rmse"],baseline["metrics"]["rmse"])

    def test_invalid_schedule_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            Config(command_max=0)
        with self.assertRaises(ValueError):
            Config(reference_max=1.5)


if __name__=="__main__":unittest.main()
