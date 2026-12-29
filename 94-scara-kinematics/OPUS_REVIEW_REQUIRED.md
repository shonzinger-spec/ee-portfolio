# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The transform, both elbow branches, the inner hole and the joint limits are correct. 20,000 random poses matched an independent calculation. Problems corrected:

- The shoulder command jumped almost a full turn when a path crossed 180 degrees. The angle is now continuous, or the path is rejected.
- A valid shoulder angle outside -180 to 180 degrees was rejected even when the joint limits allowed it.
- Waypoints between sample periods were skipped, by up to 20 mm in one trial.
- Paths near full reach raised no warning. Near-singular samples and peak joint rates are now reported.

## Remaining limits

Joint speed is reported but not limited, and velocity still changes abruptly at corners.
