# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The light, panel and aging equations are correct. Problems corrected:

- **The voltage search used the wrong rule.** It reversed only when a step up lost power, so it could keep stepping down as power fell. It collected about 93% of the available energy. It now reverses whenever a step loses power and collects 99.6%.
- **The voltage filter did more harm than good.** It assumed a power curve unlike the panel's and was off by about 4.9 V. It now measures the slope of power against voltage and corrects the panel model's own prediction, with a typical error of 0.06 V.
- **The controller used the hidden answer:** the simulated panel's true wear limited its voltage. It now uses only sensor readings and its own estimate.
- **Aging was confused with temperature.** A 5 °C sensor error drove the estimate to zero. Aging is now measured once a day at half voltage, where temperature hardly matters.
- The voltage error was recorded as zero in the dark. It is now left blank.
- Invalid settings were accepted.
- Eight of eleven planted faults passed the tests. The gate now catches eighteen.

## Remaining limits

**The aging estimate is only as good as the light sensor.** A 1% light error shifts it by about 1 percentage point, more than half of the year's 1.8 points. The estimator and the simulated panel share the same equations, so agreement between them does not validate either for a real panel. Plain perturb-and-observe, with its rule corrected, collects as much energy as the estimator; the estimator adds the health measurement and a steadier voltage. Distance, tilt and eclipses follow a made-up schedule.
