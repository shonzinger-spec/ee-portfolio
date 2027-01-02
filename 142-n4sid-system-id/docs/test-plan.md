# Verification plan

- Check the block-Hankel layout and the simulator step by step.
- Recover the plant's impulse response from clean and noisy data, whatever the working level and the units.
- Compare the covariances and the implied gain with the best predictor, calculated from the known noise.
- Refuse constant, identical or too simple inputs, flat outputs, short logs and impossible orders.
- Check that predictions use only the inputs and the first outputs, and that the test notices a plant that has changed.
- Run both command lines, and get the same model from the exported CSV log.
- Break twenty-one rules one at a time; a test must fail for each.

These checks use simulated data. They do not establish accuracy on a real process.
