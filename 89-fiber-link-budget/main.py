"""Fiber optic dispersion link budget tool - validation script.

Builds a long-haul single-mode link (10 x 80 km spans, EDFA after each
span), computes attenuation, chromatic dispersion, PMD, cascaded OSNR
and the BER curve, and checks each against the analytic model.
One PASS/FAIL line per check, METRIC lines for the README numbers,
figures into docs/img/.

    python3 main.py

Everything is simulation with textbook formulas and generic G.652-like
constants: no fiber was measured, no hardware exists, and nothing here
is a claim about a real product or standard compliance.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fiber_link import Link, Span, ber_curve, ber_from_osnr_db  # noqa: E402
from fiber_link.edfa import B0_HZ, H, NU  # noqa: E402
from fiber_link.link import dbm_to_w  # noqa: E402

DESIGN = dict(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
              bitrate_gbps=2.5, linewidth_nm=0.01, sensitivity_dbm=-21.0)


class Report:
    def __init__(self):
        self.results = []
        self.metrics = {}
        self.sections = 0

    def section(self, title):
        self.sections += 1
        print(f"\n[{self.sections}] {title}")

    def check(self, check_id, description, passed, detail):
        self.results.append((check_id, bool(passed)))
        print(f"  {check_id} {description:<52s} {detail:<46s} "
              f"{'PASS' if passed else 'FAIL'}")

    def metric(self, name, value):
        self.metrics[name] = float(value)
        print(f"    METRIC {name} = {value:.6g}")


def print_configuration():
    s = DESIGN["span"]
    print("Configuration")
    print(f"  fiber: alpha {s.alpha_db_km} dB/km, splice "
          f"{s.splice_loss_db} dB x {s.splices}, connector "
          f"{s.connector_loss_db} dB, D {s.dispersion_ps_nm_km} ps/nm/km, "
          f"PMD {s.pmd_ps_sqrt_km} ps/sqrt(km), lambda 1550 nm")
    print(f"  design link: {DESIGN['n_spans']} x {s.length_km} km spans, "
          f"EDFA gain = span loss, NF 4.5 dB, ref BW 0.1 nm = "
          f"{B0_HZ / 1e9:.1f} GHz")
    print(f"  design traffic: {DESIGN['bitrate_gbps']} Gb/s OOK, source "
          f"linewidth {DESIGN['linewidth_nm']} nm, sensitivity "
          f"{DESIGN['sensitivity_dbm']} dBm; TX {DESIGN['tx_power_dbm']} dBm")
    print("  deterministic: closed-form models, no randomness")


def run_checks(make_plots=True):
    rep = Report()
    print("Fiber dispersion link budget 89 - main.py (simulated link; "
          "textbook models, no hardware, no compliance claim)")
    print_configuration()
    img_dir = Path(__file__).resolve().parent / "docs" / "img"
    if make_plots:
        img_dir.mkdir(parents=True, exist_ok=True)

    span = Span(80.0)
    link = Link(**DESIGN)

    # ============================================ 1 attenuation / budget
    rep.section("Span attenuation and power budget")
    expect_loss = 0.20 * 80 + 0.08 * 8 + 0.5
    rep.check("F01", "80 km span loss = alpha*L + splices + connector",
              abs(span.loss_db() - expect_loss) < 1e-12,
              f"{span.loss_db():.2f} dB (expected {expect_loss:.2f})")
    rep.metric("span_loss_db", span.loss_db())

    r = link.result()
    rep.check("F02", "design link (10 x 80 km) closes with margin",
              r.margin_db > 20.0,
              f"raw loss {r.raw_loss_db:.1f} dB, rx {r.rx_power_dbm:.1f} "
              f"dBm, penalty {r.disp_penalty_db:.2f} dB, margin "
              f"{r.margin_db:.1f} dB")
    rep.metric("raw_loss_db", r.raw_loss_db)
    rep.metric("design_margin_db", r.margin_db)
    rep.metric("design_penalty_db", r.disp_penalty_db)

    link40 = Link(tx_power_dbm=0.0, n_spans=40, span=Span(80.0),
                  bitrate_gbps=40.0, linewidth_nm=0.01,
                  sensitivity_dbm=-21.0)
    r40 = link40.result()
    rep.check("F03", "margin shrinks with distance; 40 spans @ 40 Gb/s "
              "pays > 10 dB dispersion penalty",
              r40.margin_db < r.margin_db and r40.disp_penalty_db > 10.0,
              f"margin {r40.margin_db:.1f} dB vs {r.margin_db:.1f} dB; "
              f"penalty {r40.disp_penalty_db:.1f} dB")
    rep.metric("margin_40spans_40g_db", r40.margin_db)
    rep.metric("penalty_40spans_40g_db", r40.disp_penalty_db)

    # ============================================ 2 OSNR cascade
    rep.section("EDFA chain and cascaded OSNR")
    # analytic expectation from first principles (independent of the EDFA
    # class, so a broken noise figure cannot satisfy it)
    g_lin = 10.0 ** (span.loss_db() / 10.0)
    p_ase = 2.0 * 10.0 ** (4.5 / 10.0) * H * NU * B0_HZ * (g_lin - 1.0)
    expect_span_osnr = 10 * math.log10(dbm_to_w(0.0) / p_ase)
    expect_total = expect_span_osnr - 10 * math.log10(10)
    rep.check("O01", "10-span OSNR matches analytic cascade "
              "(P_tx / (N * P_ase))",
              abs(r.osnr_db - expect_total) < 0.01
              and abs(r.span_osnr_db[0] - expect_span_osnr) < 0.01,
              f"measured {r.osnr_db:.2f} dB, analytic {expect_total:.2f} dB "
              f"(per-span {r.span_osnr_db[0]:.2f} dB)")
    rep.metric("osnr_1span_db", r.span_osnr_db[0])
    rep.metric("osnr_10spans_db", r.osnr_db)

    osnrs = [Link(tx_power_dbm=0.0, n_spans=n, span=Span(80.0),
                  bitrate_gbps=2.5).result().osnr_db for n in range(1, 11)]
    rep.check("O02", "OSNR strictly decreases with span count",
              all(a > b for a, b in zip(osnrs, osnrs[1:])),
              f"{osnrs[0]:.1f} dB (1 span) -> {osnrs[-1]:.1f} dB (10 spans)")
    rep.metric("osnr_first_db", osnrs[0])
    rep.metric("osnr_last_db", osnrs[-1])

    # ============================================ 3 dispersion / PMD
    rep.section("Chromatic dispersion, penalty and PMD")
    rep.check("C01", "accumulated CD = D * total km",
              abs(r.cd_ps_nm - 17.0 * 800) < 1e-9,
              f"{r.cd_ps_nm:.0f} ps/nm over {r.total_km:.0f} km")
    rep.metric("cd_ps_nm", r.cd_ps_nm)

    link10g = Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                   bitrate_gbps=10.0, linewidth_nm=0.01)
    reach = link10g.dispersion_limited_reach_km()
    expect_reach = (1e12 / 10e9) / (17.0 * 0.01)
    r10g = link10g.result()
    rep.check("C02", "10 Gb/s dispersion-limited reach = T_bit/(D*d_lambda);"
              " 800 km exceeds it and pays > 2 dB",
              abs(reach - expect_reach) / expect_reach < 0.01
              and reach < 800.0 and r10g.disp_penalty_db > 2.0,
              f"reach {reach:.1f} km (expected {expect_reach:.1f}), "
              f"penalty at 800 km {r10g.disp_penalty_db:.2f} dB")
    rep.metric("reach_10g_km", reach)
    rep.metric("penalty_10g_800km_db", r10g.disp_penalty_db)

    pmd_expect = 0.1 * math.sqrt(800)
    t_bit = 1e12 / (2.5e9)
    rep.check("P01", "PMD = D_pmd*sqrt(L) and stays under 0.1 bit period "
              "at 2.5 Gb/s",
              abs(r.pmd_ps - pmd_expect) < 1e-12 and r.pmd_ps < 0.1 * t_bit,
              f"PMD {r.pmd_ps:.3f} ps (expected {pmd_expect:.3f}), "
              f"{100 * r.pmd_ps / t_bit:.1f}% of bit period")
    rep.metric("pmd_ps", r.pmd_ps)

    # ============================================ 4 BER
    rep.section("OSNR -> BER curve")
    ber_design = ber_from_osnr_db(r.osnr_eff_db)
    rep.check("B01", "BER at design point (2.5 Gb/s, 10 spans) below 1e-12",
              ber_design < 1e-12,
              f"OSNR_eff {r.osnr_eff_db:.2f} dB -> BER {ber_design:.2e}")
    rep.metric("ber_design", ber_design)

    sweep = [0.0, 2.5, 5.0, 7.5, 10.0]
    bers = ber_curve(sweep, Link(**DESIGN))
    rep.check("B02", "BER strictly decreases over TX sweep 0..10 dBm",
              all(a > b for a, b in zip(bers, bers[1:])) and bers[0] < 1.0,
              " -> ".join(f"{b:.1e}" for b in bers))
    for tx, b in zip(sweep, bers):
        rep.metric(f"ber_tx{tx:g}dBm", b)

    link_low = Link(tx_power_dbm=-20.0, n_spans=10, span=Span(80.0),
                    bitrate_gbps=2.5, linewidth_nm=0.01)
    ber_low = ber_from_osnr_db(link_low.result().osnr_eff_db)
    rep.check("B03", "BER at -20 dBm TX is worse than 1e-3",
              ber_low > 1e-3, f"BER {ber_low:.2e}")
    rep.metric("ber_tx-20dBm", ber_low)

    if make_plots:
        _make_figures(img_dir, link)

    ok = all(p for _cid, p in rep.results)
    if ok:
        return rep.results, rep.metrics, True
    return rep.results, rep.metrics, False


def _make_figures(img_dir, link):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # 1: OSNR vs span count
    ns = list(range(1, 13))
    osnrs = [Link(tx_power_dbm=0.0, n_spans=n, span=Span(80.0),
                  bitrate_gbps=2.5).result().osnr_db for n in ns]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(ns, osnrs, "o-", color="tab:blue")
    ax.set_xlabel("number of 80 km spans")
    ax.set_ylabel("cascaded OSNR (dB, 0.1 nm)")
    ax.set_title("OSNR falls 10 dB per 10 spans (noise powers add)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "osnr_vs_spans.png", dpi=130)
    plt.close(fig)

    # 2: BER vs TX power, and dispersion penalty vs distance at 10 Gb/s
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    sweep = [-20, -15, -10, -5, 0, 5, 10]
    bers = ber_curve(sweep, Link(tx_power_dbm=0.0, n_spans=10, span=Span(80.0),
                                  bitrate_gbps=2.5, linewidth_nm=0.01))
    axes[0].semilogy(sweep, [max(b, 1e-300) for b in bers], "o-",
                     color="tab:red")
    axes[0].axhline(1e-12, color="gray", ls="--", lw=1)
    axes[0].set_xlabel("TX power (dBm)")
    axes[0].set_ylabel("BER")
    axes[0].set_title("BER vs TX power (10 x 80 km, 2.5 Gb/s)")
    axes[0].grid(alpha=0.3, which="both")
    ns2 = list(range(1, 13))
    pens = [Link(tx_power_dbm=0.0, n_spans=n, span=Span(80.0),
                 bitrate_gbps=10.0, linewidth_nm=0.01).result()
            .disp_penalty_db for n in ns2]
    axes[1].plot([n * 80 for n in ns2], pens, "s-", color="tab:orange")
    axes[1].axhline(3.0, color="gray", ls="--", lw=1)
    axes[1].set_xlabel("link distance (km)")
    axes[1].set_ylabel("dispersion penalty (dB)")
    axes[1].set_title("Chromatic dispersion penalty at 10 Gb/s (0.01 nm)")
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(img_dir / "ber_and_penalty.png", dpi=130)
    plt.close(fig)


def main():
    _results, _metrics, ok = run_checks(make_plots=True)
    n = len(_results)
    passed = sum(1 for _c, p in _results if p)
    print(f"\n{passed}/{n} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
