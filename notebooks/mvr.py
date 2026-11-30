import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", css_file="notebooks/mvr-dark.css")


@app.cell
def _():
    import marimo as mo
    import math
    import matplotlib.pyplot as plt

    return math, mo, plt


@app.cell
def _(mo):
    header = mo.Html(
        '<div style="display:flex;align-items:center;gap:14px;'
        'background:#0b0b10;border:1px solid #26262f;border-radius:14px;'
        'padding:16px 22px;margin-bottom:6px">'
        '<svg width="34" height="34" viewBox="0 0 24 24">'
        '<path d="M12 1 L23 12 L12 23 L1 12 Z" fill="none" stroke="#ff2e88" '
        'stroke-width="2"/><path d="M12 6 L18 12 L12 18 L6 12 Z" '
        'fill="#ff2e88" opacity="0.85"/></svg>'
        '<div>'
        '<div style="font-size:24px;font-weight:700;color:#f5f5f7;'
        'letter-spacing:0.2px">MVR Evaporator Calculator</div>'
        '<div style="font-size:13px;color:#9a9aad">Mechanical Vapor '
        'Recompression · Separation Processes</div>'
        '</div></div>'
    )
    mo.vstack([
        header,
        mo.md(
        "# Mechanical Vapor Recompression (MVR) Evaporator\n\n"
        "**What this is:** an interactive calculator for a single-effect MVR "
        "evaporator. Water evaporated from the feed is compressed, and the hot "
        "compressed vapor is condensed back into the evaporator to supply the "
        "heat of evaporation — so the main operating cost is compressor "
        "electricity, not steam.\n\n"
        "**Start with a real process:** pick an industrial preset below "
        "(lithium hydroxide refining, dairy whey, or brine/ZLD) and the "
        "sliders load that scenario — then tweak freely. The interesting "
        "design question is the trade-off: a **low** pressure ratio is cheap "
        "to run (OpEx) but gives a tiny temperature driving force, so the "
        "heat exchanger area — and equipment cost (CapEx) — explodes. A "
        "**high** pressure ratio does the opposite. The Total Annualized "
        "Cost plot puts both in $/yr and finds the optimum."
        ),
    ])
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
                    steam_price, n_effects, hx_cost_m2, comp_cost_kw):
        """MVR model v1.2. Returns a dict of results.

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

        # 4b. Compressor suction volumetric flow (ideal gas at P1, T_boil).
        #     This is what sizes the machine: at vacuum the vapor is thin,
        #     so the volumetric flow is enormous even for modest mass flow.
        r_water = 0.4615  # kJ/kg-K
        rho_suction = p1_kpa / (r_water * t1_k)  # kg/m^3
        suction_m3_hr = vapor_kg_hr / rho_suction if rho_suction > 0 else 0.0

        # 5. Duty recycled, COP, and heat exchanger area A = Q / (U * dT)
        duty_kw = vapor_kg_s * latent_heat_kj_kg(t_evap_c)
        cop = duty_kw / power_kw if power_kw > 0 else 0.0
        area_m2 = duty_kw / (u_kw_m2k * approach_c) if approach_c > 0 else None

        # 6. MVR electricity economics
        vapor_t_hr = vapor_kg_hr / 1000.0
        cost_hr = power_kw * elec_price
        cost_year = cost_hr * 8000

        # 7. Multi-effect steam baseline for the same duty.
        #    Plant heating steam is low-pressure steam (~2-3 bar,
        #    lambda ~ 2200 kJ/kg), not 100 deg C steam. Steam economy is
        #    ~0.85 per effect, so N effects need ~1/(0.85*N) of the steam.
        steam_lambda = 2200.0
        steam_kg_hr = (duty_kw * 3600.0 / steam_lambda) / (0.85 * n_effects)
        steam_cost_hr = (steam_kg_hr / 1000.0) * steam_price
        steam_cost_year = steam_cost_hr * 8000
        savings_pct = (
            100.0 * (steam_cost_year - cost_year) / steam_cost_year
            if steam_cost_year > 0 else 0.0
        )

        # 8. Total Annualized Cost: installed CapEx straight-lined over a
        #    10-year life, plus the electricity OpEx.
        if area_m2 is not None:
            capex = area_m2 * hx_cost_m2 + power_kw * comp_cost_kw
            capex_year = capex / 10.0
            tac_year = capex_year + cost_year
            savings_year = steam_cost_year - cost_year
            payback_years = (
                capex / savings_year if savings_year > 0 else None
            )
        else:
            capex = capex_year = tac_year = payback_years = None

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
            "suction_m3_hr": suction_m3_hr,
            "rho_suction": rho_suction,
            "specific_kwh_per_t": power_kw / vapor_t_hr if vapor_t_hr > 0 else 0.0,
            "cost_hr": cost_hr,
            "cost_per_t": cost_hr / vapor_t_hr if vapor_t_hr > 0 else 0.0,
            "cost_year": cost_year,
            "steam_t_hr": steam_kg_hr / 1000.0,
            "steam_cost_hr": steam_cost_hr,
            "steam_cost_year": steam_cost_year,
            "savings_pct": savings_pct,
            "savings_year": steam_cost_year - cost_year,
            "capex": capex,
            "capex_year": capex_year,
            "tac_year": tac_year,
            "payback_years": payback_years,
        }

    return compute_mvr, latent_heat_kj_kg, psat_kpa, tsat_c


@app.cell
def _(mo):
    preset = mo.ui.dropdown(
        options=[
            "Custom (generic defaults)",
            "Lithium Hydroxide (LiOH) Refining",
            "Dairy / Whey Concentration",
            "Industrial Brine / ZLD (NaCl)",
        ],
        value="Custom (generic defaults)",
        label="Real-world process preset — loads the sliders below",
    )
    return (preset,)


@app.cell
def _(mo, preset):
    presets = {
        "Custom (generic defaults)": dict(
            feed=5000, wt_in=10, wt_out=40, t_evap=80, bpe=2, pr=1.8,
            eff=0.75, u=2.5, elec=0.12, steam=25, n_eff=3,
            hx_cost=2000, comp_cost=1600),
        # LiOH saturates around 11-16 wt%, so concentration stops ~12%;
        # strong BPE for a concentrated hydroxide solution.
        "Lithium Hydroxide (LiOH) Refining": dict(
            feed=6000, wt_in=5, wt_out=12, t_evap=80, bpe=5, pr=2.0,
            eff=0.75, u=2.5, elec=0.12, steam=25, n_eff=3,
            hx_cost=2200, comp_cost=1600),
        # Whey is heat-sensitive: evaporate cool under vacuum, low BPE,
        # clean surfaces give a high U.
        "Dairy / Whey Concentration": dict(
            feed=10000, wt_in=6, wt_out=45, t_evap=62, bpe=1, pr=1.6,
            eff=0.75, u=2.8, elec=0.12, steam=25, n_eff=4,
            hx_cost=2000, comp_cost=1600),
        # NaCl brine near its ~26-28 wt% solubility limit: high BPE and
        # fouling, so a lower U and pricier (corrosion-resistant) HX.
        "Industrial Brine / ZLD (NaCl)": dict(
            feed=5000, wt_in=10, wt_out=26, t_evap=90, bpe=7, pr=2.2,
            eff=0.72, u=1.8, elec=0.12, steam=25, n_eff=3,
            hx_cost=2500, comp_cost=1800),
    }
    v = presets[preset.value]
    feed = mo.ui.slider(100, 20000, step=100, value=v["feed"],
                        label="Feed flow rate (kg/hr)", show_value=True)
    wt_in = mo.ui.slider(1, 40, step=0.5, value=v["wt_in"],
                         label="Inlet concentration (wt%)", show_value=True)
    wt_out = mo.ui.slider(5, 70, step=0.5, value=v["wt_out"],
                          label="Target outlet concentration (wt%)",
                          show_value=True)
    t_evap = mo.ui.slider(60, 100, step=1, value=v["t_evap"],
                          label="Evaporator saturation temp, pure water (°C)",
                          show_value=True)
    bpe = mo.ui.slider(0, 10, step=0.5, value=v["bpe"],
                       label="Boiling point elevation (°C)", show_value=True)
    pressure_ratio = mo.ui.slider(1.2, 3.0, step=0.05, value=v["pr"],
                                  label="Compressor pressure ratio (-)",
                                  show_value=True)
    efficiency = mo.ui.slider(0.60, 0.90, step=0.01, value=v["eff"],
                              label="Compressor isentropic efficiency (-)",
                              show_value=True)
    u_value = mo.ui.slider(1.5, 3.0, step=0.1, value=v["u"],
                           label="Overall heat transfer coeff. U (kW/m²·K)",
                           show_value=True)
    elec_price = mo.ui.slider(0.05, 0.30, step=0.01, value=v["elec"],
                              label="Electricity price ($/kWh)",
                              show_value=True)
    steam_price = mo.ui.slider(15, 35, step=1, value=v["steam"],
                               label="Steam price, for comparison ($/tonne)",
                               show_value=True)
    n_effects = mo.ui.slider(1, 5, step=1, value=v["n_eff"],
                             label="Effects in steam baseline (-)",
                             show_value=True)
    hx_cost = mo.ui.slider(1000, 3000, step=100, value=v["hx_cost"],
                           label="HX installed cost ($/m²)",
                           show_value=True)
    comp_cost = mo.ui.slider(1000, 2500, step=100, value=v["comp_cost"],
                             label="Compressor installed cost ($/kW)",
                             show_value=True)
    return (bpe, comp_cost, elec_price, efficiency, feed, hx_cost, n_effects,
            pressure_ratio, steam_price, t_evap, u_value, wt_in, wt_out)


@app.cell
def _():
    # Inputs are placed by the dashboard layout cell below.
    return


@app.cell
def _(bpe, comp_cost, compute_mvr, elec_price, efficiency, feed, hx_cost,
       n_effects, pressure_ratio, steam_price, t_evap, u_value, wt_in, wt_out):
    valid = wt_out.value > wt_in.value
    results = None
    if valid:
        results = compute_mvr(
            feed.value, wt_in.value, wt_out.value, pressure_ratio.value,
            efficiency.value, elec_price.value, t_evap.value, bpe.value,
            u_value.value, steam_price.value, n_effects.value,
            hx_cost.value, comp_cost.value,
        )
    feasible = results is not None and results["approach_c"] > 0
    return feasible, results, valid


@app.cell
def _(feasible, feed, mo, results, valid, wt_in, wt_out):
    # ---- Live process flow diagram (inline SVG, WASM-safe) ----
    # Detailed neon PFD: vessel evaporator, centrifugal compressor,
    # plate heat exchanger, valves and a legend — values update live.
    if results is None:
        f_l1 = f_l2 = ev_l1 = ev_l2 = "—"
        cp_l1 = cp_l2 = cp_l3 = hx_l1 = hx_l2 = "—"
        dis_l2 = cond_v = prod_v = "—"
    else:
        f_l1 = f"F = {feed.value:,.0f} kg/hr"
        f_l2 = f"x_in = {wt_in.value:.1f} wt%"
        ev_l1 = f"T_boil = {results['boiling_c']:.1f} °C"
        ev_l2 = f"P1 = {results['p1_kpa']:.1f} kPa"
        cp_l1 = f"PR = {results['p2_kpa'] / results['p1_kpa']:.2f}"
        cp_l2 = f"W = {results['power_kw']:,.0f} kW"
        cp_l3 = f"suction = {results['suction_m3_hr']:,.0f} m³/hr"
        hx_l1 = f"T_cond = {results['t_cond_c']:.1f} °C"
        hx_l2 = (f"A = {results['area_m2']:,.0f} m²"
                 if results['area_m2'] is not None else "A = infeasible")
        dis_l2 = (f"{results['discharge_c']:.0f} °C, "
                  f"{results['p2_kpa']:.0f} kPa")
        cond_v = f"{results['vapor_kg_hr']:,.0f} kg/hr"
        prod_v = (f"P = {results['product_kg_hr']:,.0f} kg/hr · "
                  f"x_out = {wt_out.value:.1f} wt%")
    svg = f"""
    <svg viewBox="0 0 800 470" width="100%" font-family="sans-serif"
         font-size="13">
      <defs>
        <marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="3"
                orient="auto"><path d="M0,0 L8,3 L0,6 z"
                fill="#ff2e88"/></marker>
        <marker id="arrL" markerWidth="8" markerHeight="8" refX="7" refY="3"
                orient="auto"><path d="M0,0 L8,3 L0,6 z"
                fill="#ff8ac2"/></marker>
        <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="3.2" result="b"/>
          <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/>
          </feMerge>
        </filter>
        <clipPath id="vesselClip">
          <rect x="200" y="112" width="86" height="206" rx="40"/>
        </clipPath>
      </defs>
      <rect x="0" y="0" width="800" height="470" rx="14" fill="#0b0b10"
            stroke="#26262f"/>
      <!-- feed in -->
      <text x="24" y="166" font-weight="bold" fill="#f5f5f7">Feed Flow</text>
      <text x="24" y="188" fill="#e8e8ee" font-size="12">{f_l1}</text>
      <text x="24" y="206" fill="#e8e8ee" font-size="12">{f_l2}</text>
      <g filter="url(#glow)">
      <line x1="24" y1="228" x2="196" y2="228" stroke="#ff2e88"
            stroke-width="2.5" marker-end="url(#arr)"/>
      </g>
      <g stroke="#ff2e88" stroke-width="2" fill="none">
        <path d="M104,216 L104,240 L118,228 z"/>
        <path d="M132,216 L132,240 L118,228 z"/>
        <line x1="118" y1="216" x2="118" y2="202"/>
      </g>
      <!-- evaporator vessel -->
      <rect x="200" y="112" width="86" height="206" rx="40" fill="#160d13"
            stroke="#ff2e88" stroke-width="2"/>
      <g clip-path="url(#vesselClip)">
        <rect x="200" y="248" width="86" height="70" fill="#ff2e88"
              opacity="0.45"/>
      </g>
      <line x1="252" y1="140" x2="230" y2="228" stroke="#ff8ac2"
            stroke-width="1.6" stroke-dasharray="5 4"/>
      <text x="226" y="242" fill="#ff8ac2" font-size="12">×</text>
      <!-- temperature badge -->
      <line x1="288" y1="150" x2="306" y2="150" stroke="#ff8ac2"
            stroke-width="1.6"/>
      <circle cx="320" cy="150" r="13" fill="#0b0b10" stroke="#ff8ac2"
              stroke-width="1.6"/>
      <text x="320" y="154" text-anchor="middle" fill="#e8e8ee"
            font-size="9">°C</text>
      <text x="300" y="192" font-weight="bold" fill="#f5f5f7"
            font-size="14">Evaporator</text>
      <text x="300" y="216" fill="#e8e8ee" font-size="12.5">{ev_l1}</text>
      <text x="300" y="236" fill="#e8e8ee" font-size="12.5">{ev_l2}</text>
      <!-- vapor line over the top -->
      <text x="330" y="48" fill="#e8e8ee">Vapor stream</text>
      <g filter="url(#glow)">
      <path d="M243,112 V60 H566 V112" fill="none" stroke="#ff2e88"
            stroke-width="2.5" marker-end="url(#arr)"/>
      </g>
      <g stroke="#ff2e88" stroke-width="2" fill="none">
        <path d="M408,48 L408,72 L420,60 z"/>
        <path d="M432,48 L432,72 L420,60 z"/>
      </g>
      <!-- centrifugal compressor -->
      <g filter="url(#glow)">
      <polygon points="520,110 618,136 618,188 520,214" fill="#160d13"
               stroke="#ff2e88" stroke-width="2"/>
      </g>
      <text x="569" y="244" text-anchor="middle" font-weight="bold"
            fill="#f5f5f7" font-size="13.5">Centrifugal</text>
      <text x="569" y="262" text-anchor="middle" font-weight="bold"
            fill="#f5f5f7" font-size="13.5">Vapor Compressor</text>
      <text x="569" y="286" text-anchor="middle" fill="#e8e8ee"
            font-size="12">{cp_l1}</text>
      <text x="569" y="304" text-anchor="middle" fill="#e8e8ee"
            font-size="12">{cp_l2}</text>
      <text x="569" y="322" text-anchor="middle" fill="#e8e8ee"
            font-size="12">{cp_l3}</text>
      <!-- discharge to the plate HX -->
      <text x="652" y="104" text-anchor="middle" fill="#9a9aad"
            font-size="11.5">discharge</text>
      <text x="652" y="122" text-anchor="middle" fill="#e8e8ee"
            font-size="11.5">{dis_l2}</text>
      <g filter="url(#glow)">
      <path d="M618,162 H656 V196 H676" fill="none" stroke="#ff2e88"
            stroke-width="2.5" marker-end="url(#arr)"/>
      </g>
      <!-- plate heat exchanger -->
      <rect x="680" y="168" width="86" height="164" rx="8" fill="#160d13"
            stroke="#ff2e88" stroke-width="2"/>
      <g stroke="#ff8ac2" stroke-width="3" opacity="0.75">
        <line x1="694" y1="182" x2="694" y2="318"/>
        <line x1="708" y1="182" x2="708" y2="318"/>
        <line x1="722" y1="182" x2="722" y2="318"/>
        <line x1="736" y1="182" x2="736" y2="318"/>
        <line x1="750" y1="182" x2="750" y2="318"/>
      </g>
      <text x="723" y="358" text-anchor="middle" font-weight="bold"
            fill="#f5f5f7" font-size="13.5">Plate Heat</text>
      <text x="723" y="376" text-anchor="middle" font-weight="bold"
            fill="#f5f5f7" font-size="13.5">Exchanger</text>
      <text x="723" y="398" text-anchor="middle" fill="#e8e8ee"
            font-size="12">{hx_l1}</text>
      <text x="723" y="416" text-anchor="middle" fill="#e8e8ee"
            font-size="12">{hx_l2}</text>
      <!-- condensate out -->
      <g filter="url(#glow)">
      <line x1="766" y1="300" x2="794" y2="300" stroke="#ff8ac2"
            stroke-width="2.5" marker-end="url(#arrL)"/>
      </g>
      <text transform="rotate(-90 786 300)" x="786" y="300"
            text-anchor="middle" fill="#e8e8ee" font-size="11.5">Condensate
        out · {cond_v}</text>
      <!-- liquid flow along the bottom -->
      <g filter="url(#glow)">
      <path d="M243,318 V368 H723 V340" fill="none" stroke="#ff8ac2"
            stroke-width="2.5" marker-end="url(#arrL)"/>
      </g>
      <g stroke="#ff8ac2" stroke-width="2" fill="none">
        <path d="M458,356 L458,380 L470,368 z"/>
        <path d="M482,356 L482,380 L470,368 z"/>
      </g>
      <text x="530" y="352" text-anchor="middle" fill="#e8e8ee">Liquid
        Flow</text>
      <text x="530" y="394" text-anchor="middle" fill="#9a9aad"
            font-size="11">condensed vapor returns its heat to the
        evaporator</text>
      <!-- product out (tee off the bottom line) -->
      <g filter="url(#glow)">
      <line x1="340" y1="368" x2="340" y2="398" stroke="#ff8ac2"
            stroke-width="2.5" marker-end="url(#arrL)"/>
      </g>
      <text x="340" y="422" text-anchor="middle" font-weight="bold"
            fill="#f5f5f7" font-size="12">Product</text>
      <text x="340" y="440" text-anchor="middle" fill="#e8e8ee"
            font-size="11.5">{prod_v}</text>
      <!-- legend -->
      <line x1="24" y1="404" x2="64" y2="404" stroke="#ff2e88"
            stroke-width="3"/>
      <text x="72" y="408" fill="#e8e8ee" font-size="12">Vapor Flow</text>
      <line x1="24" y1="428" x2="64" y2="428" stroke="#ff8ac2"
            stroke-width="3"/>
      <text x="72" y="432" fill="#e8e8ee" font-size="12">Liquid Flow</text>
      <line x1="24" y1="452" x2="64" y2="452" stroke="#e8e8ee"
            stroke-width="2" stroke-dasharray="5 4" marker-end="url(#arr)"/>
      <text x="72" y="456" fill="#e8e8ee" font-size="12">Flow Direction</text>
    </svg>
    """
    diagram = mo.Html(svg) if results is not None else mo.md("")
    return (diagram,)


@app.cell
def _(bpe, feasible, mo, n_effects, results, valid):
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
        def _card(label, value):
            return (
                '<div style="background:#101018;border:1px solid #26262f;'
                'border-radius:12px;padding:12px 14px">'
                '<div style="font-size:11px;letter-spacing:1.2px;'
                f'color:#9a9aad;text-transform:uppercase">{label}</div>'
                '<div style="font-size:26px;font-weight:700;color:#ff2e88;'
                f'margin-top:2px">{value}</div></div>'
            )

        def _unit(u):
            return f' <span style="font-size:14px;color:#e8e8ee">{u}</span>'

        def _row(cards):
            return mo.Html(
                '<div style="display:grid;gap:10px;'
                'grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">'
                + "".join(cards) + "</div>"
            )

        display = mo.vstack([
            mo.md("## Results"),
            _row([
                _card("Water evaporated",
                      f"{results['vapor_kg_hr']:,.0f}" + _unit("kg/hr")),
                _card("Product out",
                      f"{results['product_kg_hr']:,.0f}" + _unit("kg/hr")),
                _card("Compressor power",
                      f"{results['power_kw']:,.0f}" + _unit("kW")),
                _card("COP", f"{results['cop']:.1f}"),
            ]),
            _row([
                _card("Temperature lift",
                      f"{results['lift_c']:.1f}" + _unit("°C")),
                _card("Driving force (lift − BPE)",
                      f"{results['approach_c']:.1f}" + _unit("°C")),
                _card("Heat exchanger area",
                      f"{results['area_m2']:,.0f}" + _unit("m²")),
                _card("Specific energy",
                      f"{results['specific_kwh_per_t']:.1f}"
                      + _unit("kWh/tonne")),
                _card("Electricity cost",
                      f"${results['cost_hr']:,.2f}" + _unit("/hr")),
            ]),
            _row([
                _card("Compressor suction flow",
                      f"{results['suction_m3_hr']:,.0f}" + _unit("m³/hr")),
                _card("Total annualized cost",
                      f"${results['tac_year']:,.0f}" + _unit("/yr")),
                _card("Simple payback vs steam",
                      (f"{results['payback_years']:.1f}" + _unit("yr")
                       if results['payback_years'] is not None else "—")),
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
                f"poorly. The compressor also has to swallow "
                f"**{results['suction_m3_hr']:,.0f} m³/hr** of vapor at "
                f"suction — at {results['p1_kpa']:.0f} kPa the vapor density "
                f"is only {results['rho_suction']:.2f} kg/m³ (vs ~0.6 kg/m³ "
                f"at atmospheric pressure), which is why vacuum MVR "
                f"compressors are physically huge."
            ),
            mo.md(
                f"**Why MVR?** A conventional **{n_effects.value}-effect** "
                f"steam evaporator doing this same duty would burn "
                f"**{results['steam_t_hr']:.2f} tonnes/hr of steam** "
                f"(economy ≈ 0.85 per effect, low-pressure steam) = "
                f"\\${results['steam_cost_hr']:,.0f}/hr "
                f"(**\\${results['steam_cost_year']:,.0f}/yr**). MVR's "
                f"electricity is \\${results['cost_year']:,.0f}/yr — a saving "
                f"of **{results['savings_pct']:.0f}%** "
                f"(\\${results['savings_year']:,.0f}/yr). Against that "
                f"saving, the MVR equipment (heat exchanger + compressor, "
                f"**\\${results['capex']:,.0f}** installed) pays back in "
                f"**{results['payback_years']:.1f} years**."
                if results['payback_years'] is not None else
                f"**Why MVR?** A conventional **{n_effects.value}-effect** "
                f"steam evaporator doing this same duty would burn "
                f"**{results['steam_t_hr']:.2f} tonnes/hr of steam** = "
                f"\\${results['steam_cost_year']:,.0f}/yr, vs MVR "
                f"electricity of \\${results['cost_year']:,.0f}/yr."
            ),
        ])
    return (display,)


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
    warn_out = (
        mo.md("\n\n".join(f"⚠️ {w}" for w in warnings)) if warnings else None
    )
    return (warn_out,)


@app.cell
def _(bpe, comp_cost, compute_mvr, elec_price, efficiency, feed, hx_cost,
       n_effects, plt, pressure_ratio, steam_price, t_evap, u_value, valid,
       wt_in, wt_out):
    if valid:
        plt.rcParams.update({
            "figure.facecolor": "#0b0b10",
            "axes.facecolor": "#0b0b10",
            "axes.edgecolor": "#3a3a46",
            "axes.labelcolor": "#e8e8ee",
            "text.color": "#e8e8ee",
            "xtick.color": "#9a9aad",
            "ytick.color": "#9a9aad",
            "grid.color": "#26262f",
            "axes.grid": True,
            "grid.linewidth": 0.6,
            "savefig.facecolor": "#0b0b10",
        })
        ratios = [1.2 + 0.05 * i for i in range(37)]
        sweep = [compute_mvr(feed.value, wt_in.value, wt_out.value, r,
                             efficiency.value, elec_price.value,
                             t_evap.value, bpe.value, u_value.value,
                             steam_price.value, n_effects.value,
                             hx_cost.value, comp_cost.value)
                 for r in ratios]
        # pressure ratio below which the driving force drops under 5 deg C
        weak = [r for r, s in zip(ratios, sweep) if s["approach_c"] < 5]
        shade_to = max(weak) if weak else None

        fig, axes = plt.subplots(1, 2, figsize=(9, 3.2))
        for ax in axes:
            if shade_to is not None:
                ax.axvspan(1.2, shade_to, color="#ff2e88", alpha=0.07)
            ax.axvline(pressure_ratio.value, color="#f5f5f7", linestyle="--",
                       linewidth=1, alpha=0.65)

        cur = compute_mvr(feed.value, wt_in.value, wt_out.value,
                          pressure_ratio.value, efficiency.value,
                          elec_price.value, t_evap.value, bpe.value,
                          u_value.value, steam_price.value, n_effects.value,
                          hx_cost.value, comp_cost.value)

        axes[0].plot(ratios, [s["power_kw"] for s in sweep],
                     color="#ff2e88", linewidth=2)
        axes[0].plot([pressure_ratio.value], [cur["power_kw"]],
                     marker="o", color="#ff2e88", markersize=7,
                     markeredgecolor="white", linestyle="None")
        axes[0].set_xlabel("Pressure ratio (-)")
        axes[0].set_ylabel("Compressor power (kW)")
        axes[0].set_title("OpEx: power vs. pressure ratio")

        areas = [s["area_m2"] if s["area_m2"] is not None else float("nan")
                 for s in sweep]
        axes[1].plot(ratios, areas, color="#ff8ac2", linewidth=2)
        if cur["area_m2"] is not None:
            axes[1].plot([pressure_ratio.value], [cur["area_m2"]],
                         marker="o", color="#ff8ac2", markersize=7,
                         markeredgecolor="white", linestyle="None")
        axes[1].set_yscale("log")
        axes[1].set_xlabel("Pressure ratio (-)")
        axes[1].set_ylabel("Heat exchanger area (m², log scale)")
        axes[1].set_title("CapEx: area vs. pressure ratio")
        fig.tight_layout()
        plot_out = fig

        # --- Total Annualized Cost vs pressure ratio (U-shaped optimum) ---
        tacs = [s["tac_year"] if s["tac_year"] is not None else float("nan")
                for s in sweep]
        finite = [(r, t) for r, t in zip(ratios, tacs) if t == t]
        opt_r, opt_tac = min(finite, key=lambda rt: rt[1]) if finite else (None, None)

        fig2, ax2 = plt.subplots(figsize=(9, 3.2))
        if shade_to is not None:
            ax2.axvspan(1.2, shade_to, color="#ff2e88", alpha=0.07)
        ax2.plot(ratios, tacs, color="#ff2e88", linewidth=2)
        ax2.axvline(pressure_ratio.value, color="#f5f5f7", linestyle="--",
                    linewidth=1, alpha=0.65)
        if cur["tac_year"] is not None:
            ax2.plot([pressure_ratio.value], [cur["tac_year"]],
                     marker="o", color="#ff2e88", markersize=7,
                     markeredgecolor="white", linestyle="None")
        if opt_r is not None:
            ax2.plot([opt_r], [opt_tac], marker="*", markersize=17,
                     markerfacecolor="white", markeredgecolor="#ff2e88",
                     markeredgewidth=1.4, linestyle="None")
            ax2.annotate(f"optimum PR ≈ {opt_r:.2f}",
                         xy=(opt_r, opt_tac),
                         xytext=(opt_r + 0.15, opt_tac),
                         fontsize=9, color="#f5f5f7")
        ax2.set_xlabel("Pressure ratio (-)")
        ax2.set_ylabel("Total annualized cost ($/yr)")
        ax2.set_title("OpEx + annualized CapEx = TAC vs. pressure ratio")
        fig2.tight_layout()
        tac_out = fig2
    else:
        plot_out = None
        tac_out = None
    return plot_out, tac_out


@app.cell
def _(bpe, comp_cost, diagram, display, elec_price, efficiency, feed,
       hx_cost, mo, n_effects, plot_out, pressure_ratio, preset, steam_price,
       t_evap, tac_out, u_value, warn_out, wt_in, wt_out):
    # Dashboard layout: diagram + results + charts on the left,
    # all controls in a Parameters panel on the right.
    _left_items = [
        _x for _x in (diagram, display, warn_out, plot_out, tac_out)
        if _x is not None
    ]
    _left = mo.vstack(_left_items, gap=1.5)
    _right = mo.vstack([
        mo.md("## Parameters"),
        preset, feed, wt_in, wt_out, t_evap, bpe, pressure_ratio,
        efficiency, u_value, elec_price, steam_price, n_effects, hx_cost,
        comp_cost,
    ], gap=1)
    mo.hstack([_left, _right], widths=[2.1, 1], gap=2, align="start")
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
        "discharge temperature. The suction volumetric flow comes from the "
        "ideal-gas density at suction pressure and the solution boiling "
        "temperature — it is what physically sizes the compressor.\n"
        "5. **Heat exchanger area** — A = Q / (U · ΔT_driving force). This is "
        "the CapEx side of the trade-off: halve the driving force and you "
        "roughly double the area you have to buy.\n"
        "6. **COP, cost, and TAC** — heat duty recycled ÷ compressor power. "
        "Electricity cost is compared against a multi-effect steam "
        "evaporator doing the same duty (steam economy ≈ 0.85 per effect). "
        "Total Annualized Cost adds the installed equipment cost — heat "
        "exchanger area × $/m² plus compressor kW × $/kW, straight-lined "
        "over 10 years — to the yearly electricity bill, which is what "
        "makes the optimum pressure ratio appear.\n\n"
        "## Assumptions (v1.2)\n\n"
        "- Single effect, steady state, feed enters at its boiling point "
        "(no sensible-heat / preheating load)\n"
        "- Solute is non-volatile; only water evaporates; no crystallization\n"
        "- Presets are realistic order-of-magnitude industrial scenarios, "
        "not design data for a specific plant\n"
        "- Boiling point elevation is a manual slider (presets set typical "
        "values). In reality it rises *nonlinearly* with outlet "
        "concentration, and real systems hit a solubility limit first — "
        "e.g. LiOH saturates around 11–16 wt% at 80 °C and NaCl around "
        "26–28 wt%, so a 70 wt% target is only meaningful for very "
        "soluble systems\n"
        "- Vapor behaves as an ideal gas with constant cp = 2.0 kJ/kg·K, "
        "k = 1.33; no heat losses or fouling; motor efficiency is folded "
        "into the isentropic efficiency\n"
        "- Desuperheating of the compressor discharge is *not* modeled — the "
        "discharge superheat is displayed, and real plants spray condensate "
        "to remove most of it before the heat exchanger\n"
        "- Steam baseline: multi-effect with economy 0.85 per effect, "
        "heated by low-pressure plant steam (~2–3 bar, λ ≈ 2200 kJ/kg) — "
        "not 100 °C steam, which could not boil a solution hotter than "
        "100 °C anyway\n"
        "- Equipment costs are order-of-magnitude installed costs "
        "(stainless/titanium falling-film exchangers ≈ $1,500–2,500/m²; "
        "MVR compressors ≈ $1,200–2,000/kW), annualized straight-line "
        "over 10 years with no interest or maintenance — fine for finding "
        "the optimum, not for a budget quote\n"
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
