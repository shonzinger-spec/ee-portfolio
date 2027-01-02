import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from n4sid.model import (Config, Plant, block_hankel, fit_percent, identify_and_check, identify_n4sid, load_scenario, predict,
                         read_csv_log, simulate, suggest_order, synthetic_inputs, synthetic_plant)

ROOT = Path(__file__).resolve().parents[1]
PLANT = synthetic_plant()
U = synthetic_inputs(3000, seed=142)
Y = simulate(PLANT, U, .002, .005, seed=142)[1]


def response(A, B, C, D, count=40):
    out, x = [D], B
    for _ in range(count):
        out.append(C @ x)
        x = A @ x
    return np.array(out)


def error(model, plant=PLANT):
    """Relative difference of the impulse responses. These do not depend on how the states are chosen."""
    truth = response(plant.A, plant.B, plant.C, plant.D)
    return np.linalg.norm(response(*(model[k] for k in "ABCD")) - truth) / np.linalg.norm(truth)


def test_hankel_layout():
    x = np.array([[1, 10], [2, 20], [3, 30], [4, 40], [5, 50]])
    assert block_hankel(x, 3, 1, 2).tolist() == [[2, 3], [20, 30], [3, 4], [30, 40], [4, 5], [40, 50]]
    with pytest.raises(ValueError, match="bounds"):
        block_hankel(np.arange(5), 4, 2, 2)


def test_simulation_step_by_step():
    u, y = simulate(PLANT, [[1.0, 0.0], [0.0, 2.0], [0.0, 0.0]])
    x1 = PLANT.B @ [1, 0]
    x2 = PLANT.A @ x1 + PLANT.B @ [0, 2]
    assert y == pytest.approx(np.array([PLANT.D @ [1, 0], PLANT.C @ x1 + PLANT.D @ [0, 2], PLANT.C @ x2]))
    noisy = simulate(PLANT, np.zeros((20000, 2)), 0, .3, seed=1)[1]
    assert noisy.std(0) == pytest.approx([.3, .3], rel=.03)
    states = simulate(Plant(np.zeros((2, 2)), PLANT.B, np.eye(2), PLANT.D), np.zeros((20000, 2)), .2, 0, seed=1)[1]
    assert states.std(0) == pytest.approx([.2, .2], rel=.03)
    assert np.array_equal(noisy, simulate(PLANT, np.zeros((20000, 2)), 0, .3, seed=1)[1])


def test_clean_data_give_the_plant():
    r = identify_n4sid(U, simulate(PLANT, U)[1])
    assert error(r) < 1e-4 and r["spectral_radius"] == pytest.approx(max(abs(np.linalg.eigvals(PLANT.A))), abs=1e-5)


def test_noisy_data_give_almost_the_plant():
    r = identify_n4sid(U, Y)
    assert error(r) < .002 and r["suggested_order"] == 2
    strong = simulate(PLANT, synthetic_inputs(30000), .1, .1, seed=3)[1]  # enough noise to need the method's care
    assert error(identify_n4sid(synthetic_inputs(30000), strong, Config(2, 6))) < .02


def test_working_point_does_not_matter():
    plain, moved = identify_n4sid(U, Y), identify_n4sid(U + [3, -1], Y + [20, 50])
    assert moved["output_mean"] == pytest.approx(plain["output_mean"] + [20, 50])
    assert moved["input_mean"] == pytest.approx(plain["input_mean"] + [3, -1])
    assert error(moved) < .002


def test_units_do_not_matter():
    u_scale, y_scale = np.array([1e3, 1.0]), np.array([1.0, 1e-4])
    plant = Plant(PLANT.A, PLANT.B / u_scale, PLANT.C * y_scale[:, None], PLANT.D * y_scale[:, None] / u_scale)
    a, b = identify_n4sid(U, Y), identify_n4sid(U * u_scale, Y * y_scale)
    assert response(*(b[k] for k in "ABCD")) * u_scale / y_scale[:, None] == pytest.approx(response(*(a[k] for k in "ABCD")), abs=1e-9)
    assert error(b, plant) < .003 and b["R"] == pytest.approx(a["R"] * np.outer(y_scale, y_scale), rel=1e-6)


def steady_filter(process, measurement):
    """Error covariance of the best one-step prediction, from the Riccati recursion."""
    P = np.eye(2)
    for _ in range(3000):
        innovation = PLANT.C @ P @ PLANT.C.T + measurement**2 * np.eye(2)
        gain = PLANT.A @ P @ PLANT.C.T @ np.linalg.inv(innovation)
        P = PLANT.A @ P @ PLANT.A.T + process**2 * np.eye(2) - gain @ innovation @ gain.T
    return innovation, gain


def test_residual_covariances_are_those_of_the_best_predictor():
    u = synthetic_inputs(60000)
    r = identify_n4sid(u, simulate(PLANT, u, .1, .05, seed=9)[1], Config(2, 8))
    innovation, gain = steady_filter(.1, .05)
    assert r["R"] == pytest.approx(innovation, abs=.03 * innovation.max())
    # Same predictor, whatever the state coordinates: response to the prediction error.
    K = r["S"] @ np.linalg.inv(r["R"])
    for k in range(6):
        mine = r["C"] @ np.linalg.matrix_power(r["A"], k) @ K
        assert mine == pytest.approx(PLANT.C @ np.linalg.matrix_power(PLANT.A, k) @ gain, abs=.03)
    assert r["Q"] == pytest.approx(K @ r["R"] @ K.T, abs=.05 * np.abs(r["Q"]).max())
    assert r["one_step_rmse_by_channel"] == pytest.approx(np.sqrt(np.diag(innovation)), rel=.02)


def test_useless_data_are_refused():
    for u, message in ((np.ones((3000, 2)), "never changes"), (U[:, [0, 0]], "independently"), (np.column_stack((U[:, 0], np.ones(3000))), "input 2"),
                       (np.sin(np.arange(3000)[:, None] * [.1, .17]), "do not move enough")):
        with pytest.raises(ValueError, match=message):
            identify_n4sid(u, simulate(PLANT, u, .002, .005, seed=1)[1])
    with pytest.raises(ValueError, match="output 2"):
        identify_n4sid(U, np.column_stack((Y[:, 0], np.ones(3000))))
    with pytest.raises(ValueError, match="same number"):
        identify_n4sid(U, Y[:-1])
    with pytest.raises(ValueError, match="insufficient"):
        identify_n4sid(U[:200], Y[:200])
    with pytest.raises(ValueError, match="fewer independent states"):
        identify_n4sid(U, simulate(PLANT, U)[1] @ np.ones((2, 1)), Config(4, 12))
    for bad in ((0, 12), (2, 2), (2.5, 12), (2, 12, 0.0), (2, 12, math.nan)):
        with pytest.raises(ValueError):
            Config(*bad)


def test_order_hint():
    assert suggest_order(np.array([100, 80, 50, .1, .09, .08]), 5) == 3
    assert suggest_order(np.array([5.0, 1e-14, 1e-15]), 2) == 1


def test_prediction_uses_only_inputs_and_the_first_outputs():
    u, y = simulate(PLANT, U[:400])
    model = {"A": PLANT.A, "B": PLANT.B, "C": PLANT.C, "D": PLANT.D, "input_mean": np.zeros(2), "output_mean": np.zeros(2)}
    later = predict(model, u[100:], y[100:], 24)  # starts from an unknown state
    assert later == pytest.approx(y[100:], abs=1e-9)
    changed = y[100:].copy()
    changed[24:] += 7
    assert predict(model, u[100:], changed, 24) == pytest.approx(later, abs=1e-9)
    with pytest.raises(ValueError, match="settle"):
        predict(model, u[100:], y[100:], 2)
    assert fit_percent(np.array([[0.], [2.], [4.]]), np.array([[0.], [2.], [4.]])) == pytest.approx([100])
    assert fit_percent(np.array([[0.], [2.], [4.]]), np.array([[2.], [2.], [2.]])) == pytest.approx([0])


def test_model_is_tested_on_data_it_has_not_seen():
    r = identify_and_check(U + 3, Y + 50)
    assert r["learned_samples"] == 2100 and r["test_samples"] == 876 and min(r["test_fit_percent"]) > 97
    spoiled = Y + 50
    spoiled[2100:] = spoiled[2100:, ::-1]  # the plant changes: the learned model is the same, and the test shows it
    bad = identify_and_check(U + 3, spoiled)
    assert bad["A"] == pytest.approx(r["A"]) and max(bad["test_fit_percent"]) < 80
    assert r["test_rmse_by_channel"] == pytest.approx(np.sqrt(np.mean((Y[2124:] + 50 - r["test_predicted"][24:])**2, axis=0)))
    low = identify_and_check(U, Y, Config(1, 12))
    assert max(low["test_fit_percent"]) < 80 and low["suggested_order"] == 2
    for learn in (.1, 1.0):
        with pytest.raises(ValueError, match="learn"):
            identify_and_check(U, Y, learn=learn)
    with pytest.raises(ValueError, match="left to test"):
        identify_and_check(U[:1000], Y[:1000], learn=.95)


def test_csv_reading(tmp_path):
    path = tmp_path / "plant.csv"
    path.write_text("cmd_a,flow,cmd_b\n1,2,3\n4,5,6\n")
    u, y = read_csv_log(path, ["cmd_b", "cmd_a"], ["flow"])
    assert u.tolist() == [[3, 1], [6, 4]] and y.tolist() == [[2], [5]]
    with pytest.raises(ValueError, match="missing columns: speed"):
        read_csv_log(path, ["speed"], ["flow"])
    with pytest.raises(ValueError, match="distinct"):
        read_csv_log(path, ["flow"], ["flow"])
    for text, message in (("a,b\n1,x\n", "numeric"), ("a,b\n", "no data"), ("a,b\n1,nan\n", "finite")):
        path.write_text(text)
        with pytest.raises(ValueError, match=message):
            read_csv_log(path, ["a"], ["b"])


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "n4sid"]
    demo, again = tmp_path / "demo", tmp_path / "csv"
    subprocess.run([*command, "--scenario", str(ROOT / "examples/mimo_process.json"), "--output", str(demo)], check=True, capture_output=True)
    summary = json.loads((demo / "summary.json").read_text())
    assert summary["synthetic_reference_markov_relative_rmse"]["relative_rmse"] < .003 and summary["warnings"] == []
    with (demo / "input_output_log.csv").open() as f:
        assert abs(np.mean([float(row["y2"]) for row in csv.DictReader(f)]) - 50) < 1
    log = ["--csv", str(demo / "input_output_log.csv"), "--inputs", "u1,u2", "--outputs", "y1,y2", "--output", str(again)]
    subprocess.run([*command, *log], check=True, capture_output=True)
    first, second = (json.loads((d / "identified_model.json").read_text()) for d in (demo, again))
    assert first["A"] == second["A"] and first["output_mean"][1] == pytest.approx(50, abs=1)
    with (again / "test_prediction.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 900 and float(rows[0]["time_s"]) == pytest.approx(21) and float(rows[500]["predicted_y2"]) == pytest.approx(float(rows[500]["measured_y2"]), abs=.1)
    subprocess.run([*command, *log, "--order", "1"], check=True, capture_output=True)
    assert "suggest order 2" in json.loads((again / "summary.json").read_text())["warnings"][0]
    bad = subprocess.run([*command, *log, "--order", "0"], capture_output=True, text=True)
    assert bad.returncode == 2 and "Traceback" not in bad.stderr
    assert load_scenario(ROOT / "examples/mimo_process.json")[3][:, 0].mean() == pytest.approx(20, abs=1)
