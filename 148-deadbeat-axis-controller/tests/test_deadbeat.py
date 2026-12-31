import csv
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from deadbeat.model import (Config,controller_command,deadbeat_gains,limited_request,linear_request,load_scenario,
                            simulate,state_matrices)


ROOT=Path(__file__).resolve().parents[1]
CFG=Config()
A,B=state_matrices(CFG)


def move(distance,duration=5.0,law="time_optimal",cfg=CFG):
    return simulate(replace(cfg,duration_s=duration),[{"start_s":0,"position_ref_m":distance}],law)


class SmallMoveTests(unittest.TestCase):
    def test_closed_loop_state_matrix_is_nilpotent_in_two_steps(self):
        closed=A-B@deadbeat_gains(CFG).reshape(1,2)
        np.testing.assert_allclose(closed@closed,np.zeros((2,2)),atol=1e-11)
        self.assertGreater(np.abs(closed).max(),.1)

    def test_axis_matches_constant_acceleration(self):
        np.testing.assert_allclose(A@[1.0,2.0]+B[:,0]*3.0,[1+.02+.5*3*1e-4,2.03])

    def test_dac_aligned_step_reaches_target_in_two_updates(self):
        a=1023/CFG.dac_limit_counts*CFG.acceleration_limit
        target=a*CFG.sample_time_s**2
        trace=move(target,.05)["trace"]
        np.testing.assert_allclose(trace[:3,2],[0,target/2,target],atol=1e-14)
        np.testing.assert_allclose(trace[2:,3],0,atol=1e-14)
        self.assertEqual(trace[:3,6].tolist(),[1023,-1023,0])

    def test_close_in_the_limited_law_is_the_deadbeat_law(self):
        rng=np.random.default_rng(1);count=0
        for _ in range(2000):
            x=np.array([rng.uniform(-3e-4,3e-4),rng.uniform(-.03,.03)])
            raw=linear_request(0.0,x,CFG)
            after=A@x+B[:,0]*raw
            if abs(raw)<=4 and abs(linear_request(0.0,after,CFG))<=4:
                self.assertAlmostEqual(limited_request(0.0,x,CFG),raw,places=9);count+=1
        self.assertGreater(count,500)


class LargeMoveTests(unittest.TestCase):
    def test_moves_finish_near_the_fastest_possible_time(self):
        # From rest to rest the shortest time is 2*sqrt(distance/acceleration).
        for distance in (.001,.005,.02,.1,1.0,-1.0,3.0):
            result=move(distance)["summary"]["moves"][0]
            shortest=2*np.sqrt(abs(distance)/4)/.01
            self.assertGreaterEqual(result["updates_to_settle"],np.floor(shortest))
            self.assertLessEqual(result["updates_to_settle"],shortest+4,distance)
            self.assertLess(result["overshoot_m"],3e-5,distance)

    def test_clipping_the_linear_law_overshoots(self):
        clipped=move(.02,law="linear")["summary"]["moves"][0]
        self.assertGreater(clipped["overshoot_m"],.6*.02)
        self.assertGreater(clipped["updates_to_settle"] or 999,50)

    def test_any_starting_state_settles(self):
        rng=np.random.default_rng(5)
        for _ in range(60):
            e,v=x=np.array([rng.uniform(-1,1),rng.uniform(-3,3)])
            side=np.sign(e+v*abs(v)/8)
            shortest=side*v/4+2*np.sqrt(v*v/32+side*e/4)
            for _ in range(int(shortest/.01)+5):
                x=A@x+B[:,0]*controller_command(0.0,x,CFG)["applied_acceleration"]
            self.assertLess(abs(x[0]),2e-7)
            self.assertLess(abs(x[1]),2e-5)

    def test_limits_and_dac_steps(self):
        for reference in (1.0,-1.0):
            for law in ("time_optimal","linear"):
                u=controller_command(reference,np.zeros(2),CFG,law)
                self.assertEqual(u["dac_counts"],np.sign(reference)*2047)
                self.assertEqual(u["applied_acceleration"],np.sign(reference)*4.0)
                self.assertTrue(u["saturated"])
        u=controller_command(3.0e-4,np.zeros(2),CFG)  # asks for 3.0 m/s2: 1535.25 counts
        self.assertEqual(u["dac_counts"],1535)
        u=controller_command(2.9995e-4,np.zeros(2),CFG)  # 1534.99 counts rounds up
        self.assertEqual(u["dac_counts"],1535)
        self.assertFalse(u["saturated"])
        self.assertTrue(controller_command(4.1e-4,np.zeros(2),CFG)["saturated"])


class SimulationTests(unittest.TestCase):
    def test_each_row_is_the_state_at_its_own_time(self):
        _,cfg,segments=load_scenario(ROOT/"examples/axis.json")
        trace=simulate(cfg,segments)["trace"]
        self.assertEqual(trace[0,2:4].tolist(),[0,0])
        self.assertEqual(len(trace),301)
        self.assertAlmostEqual(trace[-1,0],3.0)
        for row,after in zip(trace,trace[1:]):
            np.testing.assert_allclose(after[2:4],A@row[2:4]+B[:,0]*row[5],atol=1e-15)
        self.assertTrue(np.all(np.abs(trace[:,6])<=2047))

    def test_reference_changes_on_time(self):
        for k in (1,7,29,57,58,115,299):
            trace=simulate(CFG,[{"start_s":0,"position_ref_m":0},{"start_s":round(k*.01,2),"position_ref_m":1e-4}])["trace"]
            self.assertEqual(int(np.flatnonzero(trace[:,1])[0]),k)

    def test_summary_definitions(self):
        r=move(.02,1.0);t=r["trace"];s=r["summary"];error=.02-t[:,2]
        self.assertAlmostEqual(s["position_rmse_m"]**2,np.mean(error**2))
        self.assertAlmostEqual(s["peak_abs_position_error_m"],.02)
        self.assertAlmostEqual(s["final_abs_position_error_m"],abs(error[-1]))
        self.assertEqual(s["saturated_sample_count"],int(np.sum(np.abs(t[:,4])>4)))
        self.assertAlmostEqual(s["moves"][0]["overshoot_m"],t[:,2].max()-.02)
        self.assertIsNone(move(1.0,.5)["summary"]["moves"][0]["updates_to_settle"])

    def test_bad_requests_are_refused(self):
        for changes in (dict(dac_bits=3),dict(dac_bits=12.5),dict(dac_bits=25),dict(acceleration_limit=float("nan")),
                        dict(sample_time_s=0.0),dict(duration_s=-1.0)):
            with self.subTest(changes),self.assertRaises(ValueError):
                Config(**changes)
        good={"start_s":0,"position_ref_m":.1}
        for segments in ([],[{**good,"start_s":.1}],[good,good],[good,{"start_s":9,"position_ref_m":.2}],
                         [good,{"start_s":3.0,"position_ref_m":.2}],
                         [{**good,"position_ref_m":float("nan")}]):
            with self.subTest(segments),self.assertRaises(ValueError):
                simulate(CFG,segments)
        for state in ([np.nan,0],[0,np.inf],[0,0,0]):
            with self.subTest(state),self.assertRaises(ValueError):
                controller_command(0.0,np.array(state),CFG,"linear")
        with self.assertRaises(ValueError):
            controller_command(0.0,np.zeros(2),CFG,"other")

    def test_command_line_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable,"-m","deadbeat","--scenario",str(ROOT/"examples/axis.json"),"--output",tmp],
                           cwd=ROOT,check=True,capture_output=True)
            rows=list(csv.DictReader((Path(tmp)/"axis_trace.csv").read_text().splitlines()))
            summary=json.loads((Path(tmp)/"summary.json").read_text())
            self.assertEqual(len(rows),summary["sample_count"])
            self.assertEqual([m["updates_to_settle"] for m in summary["moves"]],[2,16,14])
            self.assertLess(max(float(r["position_m"]) for r in rows),.02+3e-5)


if __name__=="__main__":unittest.main()
