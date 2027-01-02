# Test plan

- Calculate single paths and the whole example network by hand at one frequency.
- Compare the peak of two lossy paths with a very fine sweep and with theory.
- Get the same five peaks with 50 to 3,000 steps per decade.
- Check peak height against the valleys, and the causing parts of each peak.
- Check that ranges over the target begin and end exactly at the target, also for a very narrow one.
- Refuse bad values, duplicate names and sweeps beyond 1 GHz.
- Run the command line with the example and with another board.
- Break twenty rules one at a time; a test must fail for each.
