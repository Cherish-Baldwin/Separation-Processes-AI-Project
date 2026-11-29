# Mechanical Vapor Recompression (MVR) — Interactive Calculator

An interactive single-effect MVR evaporator calculator built as a
[marimo](https://marimo.io) notebook and published as a static website on
GitHub Pages. The whole app runs in the browser (WASM) — no server.

**Live site:** https://Cherish-Baldwin.github.io/Separation-Processes-AI-Project/
_(goes live at the first deploy — see PUBLISH.md)_

## Inputs

- Feed flow rate (kg/hr), inlet wt% and target outlet wt%
- Compressor pressure ratio and isentropic efficiency
- Electricity price ($/kWh)
- Evaporation temperature (°C) and boiling point elevation (°C)

## Outputs

Water evaporated, product rate, compressor power, temperature lift,
COP, specific energy (kWh/tonne removed), and operating cost
($/hr, $/tonne removed, $/yr at 8,000 hr).

## Run it locally

```bash
pip install -r requirements.txt
marimo edit notebooks/mvr.py
```

## How publishing works

Every push to `main` runs `.github/workflows/deploy.yml`, which exports
the notebook with `marimo export html-wasm` and deploys it to GitHub Pages.
Enable it once: repo **Settings → Pages → Source: GitHub Actions**.

## Model (v1.2)

Solute balance for product/vapor split; Antoine equation for water
saturation pressure/temperature; ideal-gas compressor work
(k = 1.33, cp = 2.0 kJ/kg·K) corrected by isentropic efficiency, with
the real discharge temperature and superheat reported; latent heat
λ ≈ 2501 − 2.43·T kJ/kg. Heat exchanger area A = Q/(U·ΔT) shows the
CapEx side of the pressure-ratio trade-off against compressor power
(OpEx). New in v1.2: real-world process presets (LiOH refining, dairy
whey, brine/ZLD) that load the sliders; a live SVG process flow
diagram with stream values on the arrows; Total Annualized Cost
(installed HX $/m² + compressor $/kW, straight-lined over 10 yr, plus
electricity) plotted against pressure ratio with the optimum marked,
and a simple payback vs. steam; a multi-effect steam baseline
(1–5 effects, economy ≈ 0.85/effect, low-pressure steam λ ≈ 2200
kJ/kg) as the "why MVR?" comparison; and compressor suction
volumetric flow from the ideal-gas density at suction conditions.
States with a non-positive temperature driving force (lift ≤ boiling
point elevation) are hard-blocked as infeasible. Feed is assumed to
enter at its boiling point; no heat losses or fouling. See the
notebook's "Assumptions" section for the full list.
