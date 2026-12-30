# Test plan

- Check the adhesion law rises to its configured peak, falls beyond it, and reaches the sliding level.
- Compare wheel and vehicle motion with an independent fine-step solution, including a wheel regaining grip.
- Check that motor work equals kinetic energy plus friction loss.
- Check that results do not depend on the control sample period.
- Check that the limiter at least doubles the speed gained on wet, leaf and ice surfaces, keeps slip below 0.1, and does not reduce dry traction.
- Check that torque returns when grip improves, and that no result exceeds the available grip.
- Check sensor resolution and filtering, surface order, and rejection of invalid configurations.
- Break thirteen rules one at a time in an isolated copy and require a test to fail each time.
