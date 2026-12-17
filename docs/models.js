// Project 82, arraybeam/model.py. Centered half-wavelength array, nine-bit phases.
export function beam(angles, steering, elements) {
  const rad = Math.PI / 180;
  const excitation = Array.from({length: elements}, (_, i) => {
    const position = (i - (elements - 1) / 2) * 0.5;
    const cycles = -position * Math.sin(steering * rad);
    return [2 * Math.PI * position, 2 * Math.PI * Math.round(cycles * 512) / 512];
  });
  const power = angles.map(angle => {
    const s = Math.sin(angle * rad);
    let re = 0, im = 0;
    for (const [distance, phase] of excitation) {
      re += Math.cos(distance * s + phase);
      im += Math.sin(distance * s + phase);
    }
    return (re * re + im * im) / elements ** 2;
  });
  const peak = Math.max(...power);
  return [angles, power.map(p => 10 * Math.log10(Math.max(p / peak, 1e-12)))];
}

// Project 01, main.py. Only the instantaneous resistive drop before the RC filter.
export function shunt([t, amps], milliohms) {
  return [t, amps.map(a => a * milliohms)];
}

// Project 86, fmcw/model.py. Noise-free first chirp with a second target at 52 m.
export function radar(times, range) {
  const phase = 4 * Math.PI * (500e6 / 40e-6) / 299792458 * 1e-6;
  return [times, ...[Math.cos, Math.sin].map(fn => times.map(t =>
    .7 * fn(phase * range * t) + .45 * fn(phase * 52 * t)))];
}
