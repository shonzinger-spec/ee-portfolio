// One sampled bearing axis. The caller bounds the accumulated error.
double control(double position, double velocity, double integral, double damping) {
    double command = -120000 * position - damping * velocity - 50000 * integral;
    const double limit = 6000000;
    return command > limit ? limit : command < -limit ? -limit : command;
}
