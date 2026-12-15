# Verification plan

- Check frame and channel array dimensions and bound the event count by selected channels per frame.
- Feed a dominant 1 kHz tone plus a weaker 3.5 kHz tone and confirm the strongest measured band is selected.
- Confirm per-frame channel ordering, event-time ordering, and that abstract slots fit inside the hop period.
- Confirm silence produces no events.
- Reject non-finite and out-of-range input and invalid frequency/slot configurations.
- Mutate strongest-band selection into weakest-band selection and require the dominant-band test to fail.
- Run the CLI, parse both CSV files and the JSON summary, and parse the SVG as XML.

These checks validate code behavior on deterministic synthetic input only. They do not establish clinical safety, speech understanding, device compatibility, or physical pulse timing.
