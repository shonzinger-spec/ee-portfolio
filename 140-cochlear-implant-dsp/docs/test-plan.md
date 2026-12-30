# Verification plan

- Place a tone in the middle of each of the twelve bands, computed by hand, and require that band to lead.
- Require equal tones to give equal envelopes in narrow and wide bands, and the stronger of two tones to win.
- Compare the summed band power of white noise with its known power.
- Compare the selection with an independent sort for 1, 4, 6 and 12 selected bands.
- Require silence, faint noise and sound outside the range to select nothing.
- Compare levels with the logarithmic curve and event times with hand calculation.
- Require that no frame uses later sound.
- Refuse invalid audio and settings, including bands without a frequency bin.
- Run the command and compare its files with the model.
- `tests/negative_gate.sh` breaks seventeen rules one at a time; a test must fail for each.

These checks cover deterministic synthetic input only. They do not establish clinical safety, speech understanding, device compatibility, or physical pulse timing.
