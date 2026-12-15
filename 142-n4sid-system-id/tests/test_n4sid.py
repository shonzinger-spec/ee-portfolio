import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from n4sid.model import (Config, Plant, block_hankel, identify_n4sid,
                        read_csv_log, simulate, synthetic_inputs,
                        synthetic_plant)


def markov(plant: Plant, count: int = 16) -> list[np.ndarray]:
    result = [plant.D]
    power = np.eye(plant.A.shape[0])
    for _ in range(1, count):
        result.append(plant.C @ power @ plant.B)
        power = power @ plant.A
    return result


class HankelTests(unittest.TestCase):
    def test_block_hankel_shifts_each_channel_by_one_sample(self):
        x = np.array([[1, 10], [2, 20], [3, 30], [4, 40], [5, 50]])
        got = block_hankel(x, block_rows=3, start=1, columns=2)
        expected = np.array([[2, 3], [20, 30], [3, 4], [30, 40], [4, 5], [40, 50]])
        np.testing.assert_array_equal(got, expected)

    def test_block_hankel_rejects_out_of_bounds(self):
        with self.assertRaises(ValueError):
            block_hankel(np.arange(5), block_rows=4, start=2, columns=2)


class IdentificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plant = synthetic_plant()
        cls.u = synthetic_inputs(3000, seed=142)
        _, cls.y = simulate(cls.plant, cls.u, .002, .005, seed=142)
        cls.result = identify_n4sid(cls.u, cls.y, Config(2, 12, .01))

    def test_recovers_transfer_behavior_under_similarity_transform(self):
        fitted = Plant(*(self.result[k] for k in ("A", "B", "C", "D")))
        truth_h, fit_h = markov(self.plant), markov(fitted)
        relative = np.sqrt(sum(np.sum((a-b)**2) for a,b in zip(truth_h,fit_h))
                           / sum(np.sum(a*a) for a in truth_h))
        self.assertLess(relative, .02)
        self.assertLess(self.result["output_rmse"], .01)
        self.assertLess(self.result["spectral_radius"], 1.0)

    def test_noise_covariance_blocks_are_finite_symmetric_psd(self):
        for key in ("Q", "R"):
            matrix = self.result[key]
            self.assertTrue(np.isfinite(matrix).all())
            np.testing.assert_allclose(matrix, matrix.T, atol=1e-12)
            self.assertGreaterEqual(float(np.linalg.eigvalsh(matrix).min()), -1e-12)
        self.assertEqual(self.result["Q"].shape, (2, 2))
        self.assertEqual(self.result["S"].shape, (2, 2))
        self.assertEqual(self.result["R"].shape, (2, 2))

    def test_input_and_output_dimensions_and_sample_count_are_checked(self):
        with self.assertRaises(ValueError):
            identify_n4sid(self.u, self.y[:-1])
        with self.assertRaises(ValueError):
            identify_n4sid(self.u[:100], self.y[:100], Config(2, 12))

    def test_csv_ingestion_uses_named_columns_and_rejects_bad_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "plant.csv"
            with path.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["cmd_a", "flow", "cmd_b", "pressure"])
                for row in range(150):
                    w.writerow([row*.1, row*.2, -row*.03, row*.05])
            u, y = read_csv_log(path, ["cmd_a", "cmd_b"], ["flow", "pressure"])
            self.assertEqual(u.shape, (150, 2))
            self.assertEqual(y.shape, (150, 2))
            with self.assertRaises(ValueError):
                read_csv_log(path, ["missing"], ["flow"])
            with path.open("w", newline="") as f:
                f.write("input,output\n0.2,not-a-number\n")
            with self.assertRaises(ValueError):
                read_csv_log(path, ["input"], ["output"])

    def test_simulation_is_reproducible_for_fixed_seed(self):
        first = simulate(self.plant, self.u[:100], .01, .02, seed=4)[1]
        second = simulate(self.plant, self.u[:100], .01, .02, seed=4)[1]
        np.testing.assert_array_equal(first, second)


if __name__ == "__main__":
    unittest.main()
