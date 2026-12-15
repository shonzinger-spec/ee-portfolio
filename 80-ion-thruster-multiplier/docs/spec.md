# Prompt 80 — scope

Implement a reproducible time-domain demonstration of a spacecraft-bus-fed, resonant-transformer-equivalent source and multi-stage Cockcroft-Walton (CW) grid supply. Show stage capacitor charging/discharge, diode-drop limits, source sag, DC load effects, output settling, and ripple with CSV/JSON/SVG artifacts.

## Boundaries

This is a reduced-order capacitor-state model. It does not solve a full switched circuit with MNA, model transformer magnetics/resonance or parasitics, assess insulation/arc behavior, size a real ion engine, or establish flight readiness. The 1000 V grid and load are illustrative.
