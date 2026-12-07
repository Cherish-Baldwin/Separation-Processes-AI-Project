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
        "**In one sentence:** instead of boiling water off with fresh "
        "steam, this machine recycles its own vapor — a compressor "
        "squeezes it so it gets hotter, and that heat does the boiling. "
        "You pay for a little electricity instead of a lot of steam.\n\n"
        "**Try it:** pick a real process, then drag the **Squeeze** "
        "slider. Squeeze gently and the heat exchanger has to be huge. "
        "Squeeze hard and the electric bill climbs. The star on the last "
        "chart marks the cheapest point in between."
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
        label="Pick a real process — loads the sliders for you",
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
    # Demo sliders — the only ones you need to touch in class.
    feed = mo.ui.slider(100, 20000, step=100, value=v["feed"],
                        label="Feed — how much liquid comes in (kg/hr)",
                        show_value=True)
    wt_in = mo.ui.slider(1, 40, step=0.5, value=v["wt_in"],
                         label="Starting strength (wt%)",
                         show_value=True)
    wt_out = mo.ui.slider(5, 70, step=0.5, value=v["wt_out"],
                          label="Target strength (wt%)",
                          show_value=True)
    t_evap = mo.ui.slider(60, 100, step=1, value=v["t_evap"],
                          label="Boiling temperature (°C)",
                          show_value=True)
    bpe = mo.ui.slider(0, 10, step=0.5, value=v["bpe"],
                       label="Boiling-point bump (°C) — solids push the boiling point up",
                       show_value=True)
    pressure_ratio = mo.ui.slider(1.2, 3.0, step=0.05, value=v["pr"],
                                  label="Squeeze — how hard the compressor squeezes the vapor",
                                  show_value=True)
    elec_price = mo.ui.slider(0.05, 0.30, step=0.01, value=v["elec"],
                              label="Electricity price ($/kWh)",
                              show_value=True)
    # Fixed for the demo — sensible values loaded from the preset above,
    # not sliders: compressor efficiency, heat-transfer U, steam price,
    # steam-evaporator size, and equipment costs.
    efficiency = v["eff"]
    u_value = v["u"]
    steam_price = v["steam"]
    n_effects = v["n_eff"]
    hx_cost = v["hx_cost"]
    comp_cost = v["comp_cost"]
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
            efficiency, elec_price.value, t_evap.value, bpe.value,
            u_value, steam_price, n_effects,
            hx_cost, comp_cost,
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
            f"⛔ **This can't work — heat would have to flow backwards.**\n\n"
            f"After the squeeze, the vapor condenses at "
            f"**{results['t_cond_c']:.1f} °C**, but the liquid itself boils "
            f"at **{results['boiling_c']:.1f} °C**. The vapor has to be "
            f"*hotter* than the liquid to heat it — here it's colder, so no "
            f"heat exchanger, however big, can run this. **Fix:** squeeze "
            f"harder (raise the pressure ratio)."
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
            mo.md("## Results — the 6 numbers that matter"),
            _row([
                _card("Water boiled off",
                      f"{results['vapor_kg_hr']:,.0f}" + _unit("kg/hr")),
                _card("Compressor power",
                      f"{results['power_kw']:,.0f}" + _unit("kW")),
                _card("Heat exchanger size",
                      f"{results['area_m2']:,.0f}" + _unit("m²")),
            ]),
            _row([
                _card("Total cost per year",
                      f"${results['tac_year']:,.0f}" + _unit("/yr")),
                _card("Cheaper than steam",
                      f"{results['savings_pct']:.0f}" + _unit("%")),
                _card("Pays for itself in",
                      (f"{results['payback_years']:.1f}" + _unit("yr")
                       if results['payback_years'] is not None else "—")),
            ]),
            mo.md(
                f"The liquid boils at **{results['boiling_c']:.1f} °C**. "
                f"After the squeeze, the vapor condenses at "
                f"**{results['t_cond_c']:.1f} °C** — that "
                f"**{results['approach_c']:.1f} °C gap** is what pushes "
                f"heat back into the evaporator."
            ),
            mo.md(
                f"**Why MVR?** A normal steam evaporator "
                f"({n_effects}-effect) doing the same job would burn "
                f"**\\${results['steam_cost_year']:,.0f}/yr** of steam. "
                f"This one runs on "
                f"**\\${results['cost_year']:,.0f}/yr** of electricity — "
                f"**{results['savings_pct']:.0f}% cheaper**."
                if results['payback_years'] is not None else
                f"**Why MVR?** A normal steam evaporator "
                f"({n_effects}-effect) doing the same job would burn "
                f"**\\${results['steam_cost_year']:,.0f}/yr** of steam, vs "
                f"**\\${results['cost_year']:,.0f}/yr** of electricity "
                f"for MVR."
            ),
        ])
    return (display,)


@app.cell
def _(feasible, mo, results):
    warnings = []
    if feasible and results is not None:
        if results["approach_c"] < 5:
            warnings.append(
                "Driving force under 5 °C — it still works, but the heat "
                "exchanger gets huge and expensive. See the second chart."
            )
        if results["lift_c"] > 30:
            warnings.append(
                "Temperature lift over 30 °C — the compressor bill climbs "
                "fast here. Usually not worth it."
            )
        if not (5 <= results["cop"] <= 25):
            warnings.append(
                "COP is outside the usual 5–25 range for MVR — "
                "double-check the sliders."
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
                             efficiency, elec_price.value,
                             t_evap.value, bpe.value, u_value,
                             steam_price, n_effects,
                             hx_cost, comp_cost)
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
                          pressure_ratio.value, efficiency,
                          elec_price.value, t_evap.value, bpe.value,
                          u_value, steam_price, n_effects,
                          hx_cost, comp_cost)

        axes[0].plot(ratios, [s["power_kw"] for s in sweep],
                     color="#ff2e88", linewidth=2)
        axes[0].plot([pressure_ratio.value], [cur["power_kw"]],
                     marker="o", color="#ff2e88", markersize=7,
                     markeredgecolor="white", linestyle="None")
        axes[0].set_xlabel("Pressure ratio (-)")
        axes[0].set_ylabel("Compressor power (kW)")
        axes[0].set_title("More squeeze = more power")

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
        axes[1].set_title("More squeeze = smaller heat exchanger")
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
            ax2.annotate(f"cheapest ≈ {opt_r:.2f}",
                         xy=(opt_r, opt_tac),
                         xytext=(opt_r + 0.15, opt_tac),
                         fontsize=9, color="#f5f5f7")
        ax2.set_xlabel("Pressure ratio (-)")
        ax2.set_ylabel("Total yearly cost ($/yr)")
        ax2.set_title("Total yearly cost — the star is the cheapest squeeze")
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
        mo.md("## Try it — start here"),
        mo.md("**These 5 tell the whole story.** The rest is "
              "already set for you."),
        preset, feed, wt_in, wt_out, pressure_ratio,
        mo.accordion({
            "Advanced — you don't need these for the demo":
                mo.vstack([
                    t_evap, bpe, elec_price,
                ]),
        }),
    ], gap=1)
    mo.hstack([_left, _right], widths=[2.1, 1], gap=2, align="start")
    return


@app.cell
def _(mo):
    slide2 = mo.md(
        "### Case Study: Battery-Grade Lithium Hydroxide Refining\n\n"
        "*Real-world industrial application*\n\n"
        "| Item | Info |\n"
        "|---|---|\n"
        "| The actual chemical separation | Tesla Lithium Refinery — Robstown, Texas |\n"
        "| 1. Feed stream | Dilute aqueous LiOH solution (leached from spodumene ore) |\n"
        "| 2. MVR evaporator / crystallizer | Concentrates up to ~12 wt% solubility limit; precipitates crystals |\n"
        "| 3. Purified outputs | Battery-grade LiOH·H₂O crystals + clean water condensate recycled |\n"
        "| Capacity | ~20,000 MT/yr battery-grade LiOH·H₂O (supports ~30 GWh/yr of EV batteries) |\n"
        "| Facility cost | $1B+ — North America's first commercial spodumene-to-LiOH refinery (operational 2026) |\n"
        "| Water saving | ~80% less water — condensate recovery recycles distilled water directly back into the plant |\n"
        "| Market context | China dominance — China leads global mineral refining, driving U.S. domestic MVR builds |\n"
        "| Key equipment & market players | Industrial MVR turbo-blowers and crystallizer trains are supplied by major process equipment leaders such as Chart Industries (Howden), GEA, and Veolia |"
    )
    slide3 = mo.md(
        "### Thermodynamics, Class Connection & Design Trade-Off\n\n"
        "*Engineering principles*\n\n"
        "**The MVR heat-integration loop:**\n\n"
        "| Step | Info |\n"
        "|---|---|\n"
        "| Feed | Feed F, x_in enters the evaporator |\n"
        "| Evaporator | T_boil = T_sat + BPE, at pressure P₁ |\n"
        "| Product out | Concentrated product (P, x_out) |\n"
        "| Vapor to compressor | Vapor (P₁) → Compressor: PR = P₂ / P₁, work W_s |\n"
        "| Hot vapor to heat exchanger | Hot vapor (P₂, T₂) → Condensing heat exchanger at T_cond(P₂) |\n"
        "| Condensate out | Clean condensate (recycled water) |\n"
        "| Heat recycle | Recycled latent heat (Q) flows from the heat exchanger back to the evaporator |\n"
        "| Class connection | Same pressure-shift latent heat trick as Linde Air Separation |\n\n"
        "**The three principles:**\n\n"
        "| # | Principle | Equation | What it means |\n"
        "|---|---|---|---|\n"
        "| 1 | Driving Force & Boiling Point Elevation | ΔT_approach = T_cond(P₂) − (T_evap + BPE) | Concentrated salt solutions boil hotter than pure water. BPE directly eats into your temperature driving force, requiring a higher pressure ratio. |\n"
        "| 2 | CapEx vs. OpEx Trade-Off | HX Area: A = Q / (U · ΔT_approach) vs. Power: W_s ∝ PR^((k−1)/k) | Low PR = cheap electricity (OpEx) but massive HX area (CapEx). High PR = compact HX but rapidly climbing compressor power. |\n"
        "| 3 | Total Annualized Cost (TAC) | TAC ($/yr) = Annualized CapEx + Electricity OpEx | Combining equipment CapEx and utility OpEx into $/yr produces a U-shaped optimization curve with a clear economic optimum PR. |"
    )
    slide4 = mo.md(
        "### Demo: MVR Evaporator Design & Optimization App\n\n"
        "*Interactive simulator — the calculator at the top of this page is the demo*\n\n"
        "| Item | Info |\n"
        "|---|---|\n"
        "| What it is | Browser-native Marimo WASM dashboard, hosted on GitHub Pages |\n"
        "| Layout | 2-column dark neon UI · Live P&ID & charts on left · Reactive sliders on right · Zero server required |\n"
        "| Live experiment | Drag Pressure Ratio down (< 5 °C warning & HX area spike) → Drag up (OpEx climbs) → Locate TAC optimum (PR ≈ 1.30) |\n\n"
        "**The three presets:**\n\n"
        "| Preset | Scenario | Watch for |\n"
        "|---|---|---|\n"
        "| 1. Lithium Hydroxide (LiOH) | 5% → 12 wt% (solubility limit) with strong hydroxide BPE (5 °C) | COP, 156 °C discharge superheat (desuperheating need), & savings vs. 3-effect steam |\n"
        "| 2. Dairy / Whey Concentration | Heat-sensitive feed runs under vacuum at 62 °C (6% → 45%, BPE 1 °C) | Suction flow balloons to 61,700 m³/hr at 62 °C vs. 13,003 m³/hr at 80 °C |\n"
        "| 3. Industrial Brine / ZLD (NaCl) | 10% → 26 wt% salt drives steep 7 °C BPE & lower U from fouling | Higher required PR and shifting optimum on the U-shaped TAC curve |"
    )
    slide5 = mo.md(
        "### Muse (Builder) ↔ Gemini (Reviewer): Back-and-Forth Critique\n\n"
        "*Cross-AI comparison & iteration*\n\n"
        "| Iteration | Muse (Builder & Deployer) | Gemini (Critique & Design) | Impact on Final App |\n"
        "|---|---|---|---|\n"
        "| v1.0 — Plan & Build | Used /plan mode; self-caught missing T_evap & BPE; built Marimo WASM app; local preview fixed 3 UI bugs ($ math mode, hidden sliders) | Critiqued v1 code: redundant Power/Cost plots hid CapEx vs. OpEx; missing steam baseline; unblocked ΔT ≤ 0; hidden 156 °C superheat | Hand-calc validated (154.9 kW, COP 15.5); exposed major thermo gaps before public deploy |\n"
        "| v1.1 — Physics Fix | Added U slider + log-scale HX Area (73 m²), hard ΔT ≤ 0 block, 61 °C superheat note, single-effect steam (81% saving); pushed to GitHub Pages | Reviewed live URL: pushed for 1-click industrial presets, multi-effect LP steam (1–5), TAC optimum + payback, live SVG, & suction m³/hr | Live deploy in 39s; upgraded from generic textbook calc to a real ChemE design tool |\n"
        "| v1.2 — Real Scenarios | Built LiOH, Dairy/Whey & ZLD presets, U-shaped TAC (PR ≈ 1.30), live SVG, & 3-effect steam; honestly flagged 81% → 52% savings drop | Verified v1.2 math; prepped 3 Q&A defenses (retrofit payback, vacuum kW pricing, 10-yr CapEx); generated dark black/pink UI mockup | Realistic 3-effect comparison ($308k vs $149k/yr); dairy vacuum suction 61,700 vs 13,003 m³/hr |\n"
        "| Final UI — Neon Polish | Built mvr-dark.css, glowing P&ID SVG, dark Matplotlib plots; refactored into 2-column layout (P&ID + charts left, sliders right) | Audited deployed code: caught duplicate title header under banner & gave projector-zoom contrast checks for live presentation | 44s deploy; looks like a custom ChemE web app while staying 100% browser-native WASM |\n\n"
        "| Who excelled | How |\n"
        "|---|---|\n"
        "| Muse (execution & deployment) | Ran code locally to self-debug 3 Marimo UI glitches, automated GitHub Actions WASM deploys, enforced security (blocked plain-chat password), and stayed honest when 3-effect steam cut headline savings from 81% to 52% |\n"
        "| Gemini (engineering critique & UX) | Caught deep ChemE gaps (CapEx/OpEx HX area, hard ΔT ≤ 0 guard, vacuum suction density, multi-effect LP steam), generated the dark neon-pink reference UI, and armed our Q&A defense on ideal-gas steam (~2–4% accuracy) & payback |"
    )
    transcript_md = "\n\n".join([
        "### Transcript",
        "**[0:00]** Okay, you can go ahead now recording.",
        "**[0:05]** All right. Hi guys. Um, today we're going to talk about uh mechanical vapor recompression.",
        "**[0:14]** Um, is pretty much one of the most expense can do in a chemical plant. You good?",
        "**[0:28]** Okay. And that is because you have to pay for boiler steam and usually",
        "**[0:35]** you would just throw the leftover vapor away. It's kind of a huge waste. But with mechanical vapor recompression or",
        "**[0:44]** as you we will probably refer it as MVR most of the time we are able to then recycle that vapor instead. So if you",
        "**[0:54]** look at this diagram here, you can see that the feed is going to enter the evaporator and then it's obviously going",
        "**[1:02]** to boil and then instead of wasting the vapor, it goes up to a compressure, a compressor that squeezes it or obviously",
        "**[1:11]** compresses it. And during that compression, it raises the pressure and the temperature so that it gets hot",
        "**[1:17]** enough to boil more feed. Um it's basically the exact same um pressure shift trick that we learned in class for",
        "**[1:26]** the Lindy air separation column. And really now all you're doing is paying",
        "**[1:34]** for a little bit of electricity instead of tons and tons of steam being wasted. So you're saving money.",
        "**[1:43]** Perfect. And so a real world example of this is te Tesla's um lithium refinery",
        "**[1:49]** down in um Robstown, Texas where they're a billion dollar plant producing about 20,000 tons of batteryra lithium.",
        "**[2:02]** And the reason why they did this is because China dominates the local lithium refining currently. So the US is",
        "**[2:09]** putting a lot of capital into it currently. So chemically they are",
        "**[2:17]** uh a concentrated liquid lithium hydroxide is about 20 or 12% solubility.",
        "**[2:24]** The reason why they do it is to crystallize the solid product so they can recycle the clean condensate water back into the plant cutting the water waste about 80%.",
        "**[2:36]** looking at the six live cards that I have over here, you can see the current statistics of that. So",
        "**[2:44]** now moving into the demo of this actually.",
        "**[2:54]** So currently the biggest biggest engineering question of this is how hard you should squeeze the vapor.",
        "**[3:02]** So if I squeeze to the left,",
        "**[3:10]** you can see that",
        "**[3:19]** the electric bill drops, but the temperature difference gets too small.",
        "**[3:24]** If I go all the way over the little Yeah.",
        "**[3:32]** So because the temperature gets too small, the heat exchanger size explodes.",
        "**[3:39]** And if I go too low, turn it right or squeeze too hard, dragging it to the",
        "**[3:48]** right, the heat exchanger gets small, but the power and electricity um cost shoots up.",
        "**[3:57]** So, this bottom chart that I have down here shows the sweet spot right here, the star, where it's the cheapest and most cost effective.",
        "**[4:09]** So, now I'm going to move over to dairy.",
        "**[4:13]** Another way they use MVR.",
        "**[4:20]** So milk products will burn if they get too hot and",
        "**[4:28]** curdle. So, this MVR runs under a vacuum at 62°",
        "**[4:35]** and the vapor volume entering the compressor",
        "**[4:43]** up here is about 61,000",
        "**[4:50]** cubic meters per hour. Because the vacuum steam is really thin and spread out. That's why vacuum compressors have to be pretty large.",
        "**[5:03]** And then now we'll go industrial brine. My final example.",
        "**[5:09]** Heavy salt water has a high boiling point elevation at 7° C and fouls the",
        "**[5:18]** heat exchanger. So you have to squeeze harder.",
        "**[5:22]** by you have to squeeze harder to keep the heat moving.",
        "**[5:30]** So that is my demo and Satie is going to move over to how we built this website.",
        "**[5:38]** All right. So how we built this site is we went back and forth between two different AI agents. Um, Muse primarily",
        "**[5:48]** built and deployed the MIMO website to the GitHub pages and Gemini acted as",
        "**[5:55]** like the engineering reviewer and helped us to critique some of the design elements and um some of the conceptual",
        "**[6:02]** elements. And so we started in planning mode so that the mass balance and all of",
        "**[6:09]** the equations were correct, locked in, good to go. And then after we had that first version",
        "**[6:17]** generated, we then gave it to Gemini to critique. Um, and it caught a bunch of big engineering gaps like there was a missing heat exchanger size trade-off.",
        "**[6:28]** Um, uh, it also it was not blocking the impossible negative temperature",
        "**[6:35]** differences. Um, so calculations weren't really making sense. And then it was only comparing against a single effect stream evaporator.",
        "**[6:47]** So, um, we went through and we decided all of those were obvious issues that needed fixed. So then Muse fixed all of",
        "**[6:55]** those and then added some real world presets um that we kind of went through up there and added a total cost curve.",
        "**[7:06]** Updated the comparison to a really a more realistic um um",
        "**[7:15]** three effect steam plant. And then um it lowered the savings from 81% to a much more realistic number.",
        "**[7:25]** Um then the next task we had to do was just to restyle the app, make it look",
        "**[7:32]** our preference. Obviously, we wanted to make it look a little pink and girly and cute. And dark mode is a big thing with",
        "**[7:40]** our generation apparently. So put it in dark mode. And then the other thing is",
        "**[7:48]** that everyone li everything lives in one browser link. Um so there's really no slides needed. We wanted to make this um",
        "**[7:56]** just one single sheet um really gets to the point. And so yeah, that was kind of like the process of how we did this.",
        "**[8:05]** Perfect. Thank you. That wasn't too bad.",
        "**[8:11]** No. Did I sound bad? Snow. No.",
    ])
    video_tab = mo.vstack([
        mo.md("### Pre-Presentation"),
        mo.Html(
            '<iframe width="100%" '
            'style="aspect-ratio:16/9;border:0;border-radius:12px" '
            'src="https://www.youtube.com/embed/_iTCmqo3lKM" '
            'title="Pre-Presentation" '
            'allow="accelerometer; autoplay; clipboard-write; '
            'encrypted-media; gyroscope; picture-in-picture" '
            'allowfullscreen></iframe>'
        ),
        mo.md("[Watch on YouTube](https://youtu.be/_iTCmqo3lKM)"),
        mo.md(transcript_md),
    ])
    mo.vstack([
        mo.md("## Presentation Slides"),
        mo.ui.tabs({
            "LiOH Case Study": slide2,
            "Thermodynamics": slide3,
            "Demo": slide4,
            "AI Critique": slide5,
            "Pre-Presentation": video_tab,
        }),
    ])
    return


@app.cell
def _(mo):
    mo.md(
        "## How it works — in 3 steps\n\n"
        "1. **Boil the water off.** Only water leaves as vapor — the "
        "solids stay behind, so the liquid left gets stronger. Feed at "
        "10% going to 40% means three quarters of it boils off.\n"
        "2. **Squeeze the vapor, reuse its heat.** The compressor "
        "squeezes the vapor so it condenses hotter, and that heat boils "
        "off more water. The vapor just has to stay hotter than the "
        "liquid, or no heat flows.\n"
        "3. **Find the cheapest squeeze.** Squeeze gently and the heat "
        "exchanger has to be huge; squeeze hard and the electric bill "
        "climbs. The star on the last chart is the cheapest point in "
        "between.\n\n"
        "## Assumptions — kept simple on purpose\n\n"
        "- One evaporator, running steady, feed already at boiling "
        "temperature\n"
        "- Only water evaporates — the solids stay in the liquid\n"
        "- Simple textbook math for comparing designs, not for building "
        "a real plant; equipment costs are rough, spread over 10 years\n\n"
        "*Built with [marimo](https://marimo.io) — this page is a Python "
        "notebook running entirely in your browser.*"
    )
    return


if __name__ == "__main__":
    app.run()
