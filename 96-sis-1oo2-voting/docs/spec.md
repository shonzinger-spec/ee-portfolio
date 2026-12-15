# Prompt 96 specification

Create a Python simulation for two analog pressure channels with one-out-of-two high trip logic. Convert synthetic 12-bit ADC readings to engineering units; detect configured out-of-range inputs, persistent cross-channel disagreement, and an injected stuck-at bit using a modeled converter self-test; issue and latch an automatic trip request. Reset requires manual acknowledgement and two valid, agreeing channels below a lower reset threshold. Generate scenario CSVs, plots, and a JSON summary.

All pressure values and ADC readings are synthetic. The application demonstrates an explicit state machine and failure injection only. It must make clear that it is not a deployable or certified safety system.
