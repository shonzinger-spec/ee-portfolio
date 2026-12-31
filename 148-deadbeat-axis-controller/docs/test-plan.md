# Verification plan

- Show that the ideal closed-loop matrix is nilpotent and that a small DAC-aligned move finishes in two updates.
- Require the limited law to equal the two-update law wherever that stays within the limit.
- Compare moves from 1 mm to 3 m with the shortest possible time, 2·sqrt(distance/acceleration), and limit overshoot to 30 µm.
- Settle from sixty random positions and speeds within five updates of the shortest time.
- Check DAC rounding and limits in both directions.
- Check that each row holds the state at its own time and that references change on time.
- Compare the summary with its definitions. Refuse invalid settings, segments and states.
- `tests/negative_gate.sh` breaks seventeen rules one at a time; a test must fail for each.

These checks validate a mathematical simulator only, not a servo drive or a machine.
