import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import math
    import matplotlib.pyplot as plt

    return math, mo, plt


@app.cell
def _(mo):
    mo.md(
        "# Mechanical Vapor Recompression (MVR) Evaporator\n\n"
        "**What this is:** an interactive calculator for a single-effect MVR "
        "evaporator. Water evaporated from the feed is compressed, and the hot "
        "compressed vapor is condensed back into the evaporator to supply the "
        "heat of evaporation — so the main operating cost is compressor "
        "electricity, not steam.\n\n"
        "Move the sliders and every result below updates live. The interesting "
        "design question is the trade-off: a **low** pressure ratio is cheap to "
        "run (OpEx) but gives a tiny temperature driving force, so the heat "
        "exchanger area — and equipment cost (CapEx) — explodes. A **high** "
        "pressure ratio does the opposite."
    )
    return


@app.cell
def _(math):
    # ---- Water / steam correlations (pure Python, WASM-safe) ----

    def psat_kpa(t_c):
        """Saturation pressure of water (kPa) at t_c (deg C), Antoine equation.

        Note: the two constant sets differ by ~0.5% at 100 deg C, so curves
        crossing 100 deg C can show a tiny kink. Negligible for estimates.
        """
        if t_c < 100:
            a, b, c = 8.07131, 1730.63, 233.426
        else:
            a, b, c = 8.14019, 1810.94, 244.485
        log10_p_mmhg = a - b / (c + t_c)
        return (10 ** log10_p_mmhg) * 0.133322

    def tsat_c(p_kpa):
        """Saturation temperature of water (deg C) at p_kpa, inverse Antoine."""
        p_mmhg = p_kpa / 0.133322
        if p_mmhg < 760:
            a, b, c = 8.07131, 1730.63, 233.426
        else:
            a, b, c = 8.14019, 1810.94, 244.485
        return b / (a - math.log10(p_mmhg)) - c

    def latent_heat_kj_kg(t_c):
        """Latent heat of vaporization of water (kJ/kg), linear fit."""
        return 2501.0 - 2.43 * t_c

    def compute_mvr(feed_kg_hr, wt_in_pct, wt_out_pct, pressure_ratio,
                    efficiency, elec_price, t_evap_c, bpe_c, u_kw_m2k,
                    steam_price):
        """MVR model v1.1. Returns a dict of results.

        t_evap_c is the pure-water saturation temperature at the evaporator
        pressure; the solution itself boils at t_evap_c + bpe_c.
        """
        # 1. Mass balance (solute does not evaporate)
        product_kg_hr = feed_kg_hr * (wt_in_pct / wt_out_pct)
        vapor_kg_hr = feed_kg_hr - product_kg_hr
        vapor_kg_s = vapor_kg_hr / 3600.0

        # 2-3. Pressures, condensing temperature, driving force
        p1_kpa = psat_kpa(t_evap_c)
        p2_kpa = pressure_ratio * p1_kpa
        t_cond_c = tsat_c(p2_kpa)
        lift_c = t_cond_c - t_evap_c
        approach_c = t_cond_c - (t_evap_c + bpe_c)
        boiling_c = t_evap_c + bpe_c

        # 4. Compressor work (vapor as ideal gas, k = 1.33, cp = 2.0 kJ/kg-K)
        k = 1.33
        cp = 2.0
        t1_k = boiling_c + 273.15
        t2s_k = t1_k * pressure_ratio ** ((k - 1) / k)
        t2_k = t1_k + (t2s_k - t1_k) / efficiency
        work_kj_kg = cp * (t2_k - t1_k)
        power_kw = vapor_kg_s * work_kj_kg
        discharge_c = t2_k - 273.15
        superheat_c = discharge_c - t_cond_c

        # 5. Duty recycled, COP, and heat exchanger area A = Q / (U * dT)
        duty_kw = vapor_kg_s * latent_heat_kj_kg(t_evap_c)
        cop = duty_kw / power_kw if power_kw > 0 else 0.0
        area_m2 = duty_kw / (u_kw_m2k * approach_c) if approach_c > 0 else None

        # 6. MVR electricity economics
        vapor_t_hr = vapor_kg_hr / 1000.0
        cost_hr = power_kw * elec_price
        cost_year = cost_hr * 8000

        # 7. Conventional steam baseline for the same duty
        #    (single effect, steam latent heat 2257 kJ/kg at 100 deg C)
        steam_kg_hr = duty_kw * 3600.0 / 2257.0
        steam_cost_hr = (steam_kg_hr / 1000.0) * steam_price
        steam_cost_year = steam_cost_hr * 8000
        savings_pct = (
            100.0 * (steam_cost_year - cost_year) / steam_cost_year
            if steam_cost_year > 0 else 0.0
        )

        return {
            "product_kg_hr": product_kg_hr,
            "vapor_kg_hr": vapor_kg_hr,
            "p1_kpa": p1_kpa,
            "p2_kpa": p2_kpa,
            "t_cond_c": t_cond_c,
            "lift_c": lift_c,
            "approach_c": approach_c,
            "boiling_c": boiling_c,
            "discharge_c": discharge_c,
            "superheat_c": superheat_c,
            "power_kw": power_kw,
            "duty_kw": duty_kw,
            "cop": cop,
            "area_m2": area_m2,
            "specific_kwh_per_t": power_kw / vapor_t_hr if vapor_t_hr > 0 else 0.0,
            "cost_hr": cost_hr,
            "cost_per_t": cost_hr / vapor_t_hr if vapor_t_hr > 0 else 0.0,
            "cost_year": cost_year,
            "steam_t_hr": steam_kg_hr / 1000.0,
            "steam_cost_hr": steam_cost_hr,
            "steam_cost_year": steam_cost_year,
            "savings_pct": savings_pct,
            "savings_year": steam_cost_year - cost_year,
        }

    return compute_mvr, latent_heat_kj_kg, psat_kpa, tsat_c


@app.cell
def _(mo):
    feed = mo.ui.slider(100, 20000, step=100, value=5000,
                        label="Feed flow rate (kg/hr)", show_value=True)
    wt_in = mo.ui.slider(1, 40, step=0.5, value=10,
                         label="Inlet concentration (wt%)", show_value=True)
    wt_out = mo.ui.slider(5, 70, step=0.5, value=40,
                          label="Target outlet concentration (wt%)",
                          show_value=True)
    t_evap = mo.ui.slider(60, 100, step=1, value=80,
                          label="Evaporator saturation temp, pure water (°C)",
                          show_value=True)
    bpe = mo.ui.slider(0, 10, step=0.5, value=2,
                       label="Boiling point elevation (°C)", show_value=True)
    pressure_ratio = mo.ui.slider(1.2, 3.0, step=0.05, value=1.8,
                                  label="Compressor pressure ratio (-)",
                                  show_value=True)
    efficiency = mo.ui.slider(0.60, 0.90, step=0.01, value=0.75,
                              label="Compressor isentropic efficiency (-)",
                              show_value=True)
    u_value = mo.ui.slider(1.5, 3.0, step=0.1, value=2.5,
                           label="Overall heat transfer coeff. U (kW/m²·K)",
                           show_value=True)
    elec_price = mo.ui.slider(0.05, 0.30, step=0.01, value=0.12,
                              label="Electricity price ($/kWh)",
                              show_value=True)
    steam_price = mo.ui.slider(15, 35, step=1, value=25,
                               label="Steam price, for comparison ($/tonne)",
                               show_value=True)
    return (bpe, elec_price, efficiency, feed, pressure_ratio, steam_price,
            t_evap, u_value, wt_in, wt_out)


@app.cell
def _(bpe, elec_price, efficiency, feed, mo, pressure_ratio, steam_price,
       t_evap, u_value, wt_in, wt_out):
    mo.vstack([
        mo.md("## Inputs"),
        mo.hstack([
            mo.vstack([feed, wt_in, wt_out, t_evap, bpe]),
            mo.vstack([pressure_ratio, efficiency, u_value, elec_price,
                       steam_price]),
        ], justify="start", gap=2),
    ])
    return


@app.cell
def _(bpe, compute_mvr, elec_price, efficiency, feed, pressure_ratio,
       steam_price, t_evap, u_value, wt_in, wt_out):
    valid = wt_out.value > wt_in.value
    results = None
    if valid:
        results = compute_mvr(
            feed.value, wt_in.value, wt_out.value, pressure_ratio.value,
            efficiency.value, elec_price.value, t_evap.value, bpe.value,
            u_value.value, steam_price.value,
        )
    feasible = results is not None and results["approach_c"] > 0
    return feasible, results, valid


@app.cell
def _(bpe, feasible, mo, results, valid):
    if not valid:
        display = mo.md(
            "⚠️ **Target outlet wt% must be higher than inlet wt%** — "
            "an evaporator concentrates, it doesn't dilute. "
            "Raise the outlet slider."
        )
    elif not feasible:
        display = mo.md(
            f"⛔ **Infeasible — heat would have to flow backwards.**\n\n"
            f"The compressed vapor condenses at **{results['t_cond_c']:.1f} °C**, "
            f"but the solution boils at **{results['boiling_c']:.1f} °C** "
            f"(saturation temp + boiling point elevation). The temperature "
            f"lift ({results['lift_c']:.1f} °C) is smaller than the boiling "
            f"point elevation ({bpe.value:.1f} °C), "
            f"giving a driving force of **{results['approach_c']:.1f} °C**. "
            f"No heat exchanger, however large, can run this — raise the "
            f"pressure ratio or lower the boiling point elevation."
        )
    else:
        display = mo.vstack([
            mo.md("## Results"),
            mo.hstack([
                mo.stat(value=f"{results['vapor_kg_hr']:,.0f}",
                        label="Water evaporated (kg/hr)"),
                mo.stat(value=f"{results['product_kg_hr']:,.0f}",
                        label="Product out (kg/hr)"),
                mo.stat(value=f"{results['power_kw']:,.0f}",
                        label="Compressor power (kW)"),
                mo.stat(value=f"{results['cop']:.1f}", label="COP (-)"),
            ]),
            mo.hstack([
                mo.stat(value=f"{results['lift_c']:.1f} °C",
                        label="Temperature lift"),
                mo.stat(value=f"{results['approach_c']:.1f} °C",
                        label="Driving force (lift − BPE)"),
                mo.stat(value=f"{results['area_m2']:,.0f} m²",
                        label="Heat exchanger area"),
                mo.stat(value=f"{results['specific_kwh_per_t']:.1f}",
                        label="kWh / tonne removed"),
                mo.stat(value=f"${results['cost_hr']:,.2f}",
                        label="Electricity cost ($/hr)"),
            ]),
            mo.md(
                f"Solution boiling temp: **{results['boiling_c']:.1f} °C** · "
                f"Compressed vapor condenses at **{results['t_cond_c']:.1f} °C** "
                f"({results['p1_kpa']:.1f} → {results['p2_kpa']:.1f} kPa) · "
                f"Duty recycled: **{results['duty_kw']:,.0f} kW** · "
                f"Cost per tonne removed: **\\${results['cost_per_t']:.2f}** · "
                f"At 8,000 hr/yr: **\\${results['cost_year']:,.0f}/yr**"
            ),
            mo.md(
                f"Compressor discharge: **{results['discharge_c']:.0f} °C** — "
                f"that's **{results['superheat_c']:.0f} °C of superheat** above "
                f"the condensing temperature. Real plants spray a little "
                f"condensate into the discharge (desuperheating) before the "
                f"heat exchanger, because superheated vapor transfers heat "
                f"poorly."
            ),
            mo.md(
                f"**Why MVR?** A conventional steam evaporator doing this same "
                f"duty would burn **{results['steam_t_hr']:.2f} tonnes/hr of "
                f"steam** = \\${results['steam_cost_hr']:,.0f}/hr "
                f"(**\\${results['steam_cost_year']:,.0f}/yr**). MVR's "
                f"electricity is \\${results['cost_year']:,.0f}/yr — a saving "
                f"of **{results['savings_pct']:.0f}%** "
                f"(\\${results['savings_year']:,.0f}/yr)."
            ),
        ])
    display
    return


@app.cell
def _(feasible, mo, results):
    warnings = []
    if feasible and results is not None:
        if results["approach_c"] < 5:
            warnings.append(
                "Driving force under 5 °C — feasible, but the heat exchanger "
                "area (and cost) is getting very large. See the area plot."
            )
        if results["lift_c"] > 30:
            warnings.append(
                "Temperature lift over 30 °C — compressor power climbs fast "
                "here. This is usually uneconomic for MVR."
            )
        if not (5 <= results["cop"] <= 25):
            warnings.append(
                "COP is outside the usual 5–25 band for MVR — "
                "double-check the inputs."
            )
    mo.md("\n\n".join(f"⚠️ {w}" for w in warnings)) if warnings else None
    return


@app.cell
def _(bpe, compute_mvr, elec_price, efficiency, feed, plt, pressure_ratio,
       steam_price, t_evap, u_value, valid, wt_in, wt_out):
    if valid:
        ratios = [1.2 + 0.05 * i for i in range(37)]
        sweep = [compute_mvr(feed.value, wt_in.value, wt_out.value, r,
                             efficiency.value, elec_price.value,
                             t_evap.value, bpe.value, u_value.value,
                             steam_price.value) for r in ratios]
        # pressure ratio below which the driving force drops under 5 deg C
        weak = [r for r, s in zip(ratios, sweep) if s["approach_c"] < 5]
        shade_to = max(weak) if weak else None

        fig, axes = plt.subplots(1, 2, figsize=(9, 3.2))
        for ax in axes:
            if shade_to is not None:
                ax.axvspan(1.2, shade_to, color="red", alpha=0.10)
            ax.axvline(pressure_ratio.value, color="red", linestyle="--",
                       linewidth=1)

        cur = compute_mvr(feed.value, wt_in.value, wt_out.value,
                          pressure_ratio.value, efficiency.value,
                          elec_price.value, t_evap.value, bpe.value,
                          u_value.value, steam_price.value)

        axes[0].plot(ratios, [s["power_kw"] for s in sweep])
        axes[0].plot([pressure_ratio.value], [cur["power_kw"]],
                     marker="o", color="red", markersize=6, linestyle="None")
        axes[0].set_xlabel("Pressure ratio (-)")
        axes[0].set_ylabel("Compressor power (kW)")
        axes[0].set_title("OpEx: power vs. pressure ratio")

        areas = [s["area_m2"] if s["area_m2"] is not None else float("nan")
                 for s in sweep]
        axes[1].plot(ratios, areas)
        if cur["area_m2"] is not None:
            axes[1].plot([pressure_ratio.value], [cur["area_m2"]],
                         marker="o", color="red", markersize=6,
                         linestyle="None")
        axes[1].set_yscale("log")
        axes[1].set_xlabel("Pressure ratio (-)")
        axes[1].set_ylabel("Heat exchanger area (m², log scale)")
        axes[1].set_title("CapEx: area vs. pressure ratio")
        fig.tight_layout()
        plot_out = fig
    else:
        plot_out = None
    plot_out
    return


@app.cell
def _(mo):
    mo.md(
        "## How it works\n\n"
        "1. **Mass balance** — the solute stays in the liquid, so product flow "
        "is feed × (inlet wt% / outlet wt%), and everything else leaves as "
        "vapor.\n"
        "2. **Starting pressure** — water's saturation pressure at the "
        "evaporation temperature (Antoine equation). That temperature is the "
        "*pure-water* saturation temperature at the evaporator pressure; the "
        "solution itself boils hotter, at saturation temp + boiling point "
        "elevation.\n"
        "3. **Compression** — multiplying that pressure by the pressure ratio "
        "gives the pressure the vapor condenses at, and its saturation "
        "temperature. The gap between the condensing temperature and the "
        "solution boiling temperature is the *driving force* — it must be "
        "positive, or heat flows the wrong way and the design is infeasible.\n"
        "4. **Compressor work** — the vapor is treated as an ideal gas "
        "(k = 1.33); the isentropic temperature rise is divided by the "
        "isentropic efficiency to get real work and the real (superheated) "
        "discharge temperature.\n"
        "5. **Heat exchanger area** — A = Q / (U · ΔT_driving force). This is "
        "the CapEx side of the trade-off: halve the driving force and you "
        "roughly double the area you have to buy.\n"
        "6. **COP and cost** — heat duty recycled ÷ compressor power. "
        "Electricity cost is compared against a conventional steam evaporator "
        "doing the same duty, which is the whole reason MVR exists.\n\n"
        "## Assumptions (v1)\n\n"
        "- Single effect, steady state, feed enters at its boiling point "
        "(no sensible-heat / preheating load)\n"
        "- Solute is non-volatile; only water evaporates; no crystallization\n"
        "- Boiling point elevation is a manual slider. In reality it rises "
        "*nonlinearly* with outlet concentration, and real systems hit a "
        "solubility limit first — e.g. LiOH saturates around 11–16 wt% at "
        "80 °C and NaCl around 26–28 wt%, so a 70 wt% target is only "
        "meaningful for very soluble systems\n"
        "- Vapor behaves as an ideal gas with constant cp = 2.0 kJ/kg·K, "
        "k = 1.33; no heat losses or fouling; motor efficiency is folded "
        "into the isentropic efficiency\n"
        "- Desuperheating of the compressor discharge is *not* modeled — the "
        "discharge superheat is displayed, and real plants spray condensate "
        "to remove most of it before the heat exchanger\n"
        "- Steam baseline: single effect, steam latent heat 2257 kJ/kg at "
        "100 °C, priced per tonne with the slider\n"
        "- Latent heat and saturation properties come from simple "
        "correlations (Antoine; λ ≈ 2501 − 2.43·T kJ/kg), not full steam "
        "tables. The Antoine constants switch at 100 °C with a ~0.5% jump, "
        "so curves crossing 100 °C can show a tiny kink\n\n"
        "*Built with [marimo](https://marimo.io) — this page is a Python "
        "notebook running entirely in your browser.*"
    )
    return


if __name__ == "__main__":
    app.run()
