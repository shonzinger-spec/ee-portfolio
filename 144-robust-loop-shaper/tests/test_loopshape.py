import json
import unittest
from pathlib import Path

import numpy as np

from loopshape.model import (Controller, DesignConfig, case_metrics,
                             closed_loop_poles, design_controller,
                             load_scenario, synthetic_step, uncertain_cases)


ROOT=Path(__file__).resolve().parents[1]


class LoopShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        name,base,cfg=load_scenario(ROOT/"examples/flexible_actuator.json")
        cls.base=base; cls.cfg=cfg
        cls.design=design_controller(base,cfg)

    def test_uncertainty_set_covers_frequency_gain_and_damping_edges(self):
        cases=uncertain_cases(self.base)
        self.assertEqual(len(cases),13)
        self.assertEqual(min(c.mode1_rad_s for c in cases),.9*self.base["mode1_rad_s"])
        self.assertEqual(max(c.mode1_rad_s for c in cases),1.1*self.base["mode1_rad_s"])
        self.assertEqual(min(c.mode2_rad_s for c in cases),.9*self.base["mode2_rad_s"])
        self.assertEqual(max(c.mode2_rad_s for c in cases),1.1*self.base["mode2_rad_s"])
        self.assertEqual({round(c.gain,3) for c in cases},{.9,1.0,1.1})
        self.assertEqual({round(c.damping1/self.base["damping1"],2) for c in cases},{.8,1.0,1.2})

    def test_optimizer_finds_controller_meeting_declared_finite_case_constraints(self):
        d=self.design
        self.assertTrue(d["optimizer_success"])
        self.assertTrue(d["constraints_met"])
        self.assertEqual(len(d["metrics"]),13)
        self.assertTrue(all(m["stable"] for m in d["metrics"]))
        self.assertGreaterEqual(d["worst_phase_margin_deg"],self.cfg.phase_margin_min_deg)
        self.assertGreaterEqual(d["worst_gain_margin_db"],self.cfg.gain_margin_min_db)
        self.assertLessEqual(d["worst_sensitivity_peak"],self.cfg.sensitivity_peak_max)

    def test_selected_closed_loop_and_step_response_are_finite(self):
        controller=self.design["controller"]
        poles=closed_loop_poles(uncertain_cases(self.base)[0],controller)
        self.assertTrue(np.isfinite(poles).all())
        self.assertTrue(np.all(np.real(poles)<0))
        t,y=synthetic_step(uncertain_cases(self.base)[0],controller)
        self.assertTrue(np.isfinite(y).all())
        self.assertGreater(y[-1],.98)

    def test_objective_metrics_match_returned_controller_and_targets_validate(self):
        m=case_metrics(uncertain_cases(self.base)[0],self.design["controller"],self.cfg)
        self.assertGreater(m["phase_margin_deg"],0)
        self.assertGreater(m["gain_margin_db"],0)
        self.assertLessEqual(m["sensitivity_peak"],self.cfg.sensitivity_peak_max)
        with self.assertRaises(ValueError):
            DesignConfig(target_bandwidth_rad_s=0)

    def test_scenario_declares_only_synthetic_plant_parameters(self):
        data=json.loads((ROOT/"examples/flexible_actuator.json").read_text())
        self.assertIn("synthetic",data["name"])
        self.assertIn("mode1_rad_s",data["plant"])


if __name__=="__main__": unittest.main()
