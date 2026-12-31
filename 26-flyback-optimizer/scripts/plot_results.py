"""Plot the feasible flyback transformer candidates found by the project's optimizer."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from flyback_optimizer.design import DesignSpec, optimize, read_csv

spec = DesignSpec.from_json(ROOT / "data" / "example_design.json")
res = optimize(spec, read_csv(ROOT / "data" / "cores.csv"), read_csv(ROOT / "data" / "materials.csv"), ROOT / "data")
cands = res["candidates"]
top = cands[:20]
labels = [f"{c['core_id'].replace('ILLUSTRATIVE_', '')}\n{c['wire_id']}, N={c['turns']}" for c in top]
cu = [c["copper_loss_w"] for c in top]
fe = [c["core_loss_w"] for c in top]

fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 6), gridspec_kw={"width_ratios": [1.6, 1]})
x = range(len(top))
a1.bar(x, cu, label="copper loss", color="tab:orange")
a1.bar(x, fe, bottom=cu, label="core loss", color="tab:blue")
a1.set_xticks(list(x)); a1.set_xticklabels(labels, rotation=90, fontsize=7)
a1.set_ylabel("Loss (W)"); a1.set_title(f"Best {len(top)} of {len(cands)} feasible designs ({res['candidate_count']} screened)")
a1.grid(axis="y", alpha=0.3); a1.legend()
sc = a2.scatter([c["gap_mm"] for c in cands], [c["total_loss_w"] for c in cands],
                c=[c["flux_density_at_limit_t"] for c in cands], cmap="viridis", s=50)
a2.set_xlabel("Air gap (mm)"); a2.set_ylabel("Winding and core loss (W)")
a2.set_title("Loss vs air gap, all feasible designs"); a2.grid(alpha=0.3)
fig.colorbar(sc, ax=a2, label="Flux density at the current limit (T)")
fig.tight_layout()
out = ROOT / "docs" / "img" / "flyback_candidates.png"
fig.savefig(out, dpi=150)
print("wrote", out)
