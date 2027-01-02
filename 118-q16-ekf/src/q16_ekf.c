#include "q16_ekf.h"
#include <string.h>

static q16_t fit(int64_t v, uint32_t *sat) {
  if (v > INT32_MAX) { if (sat) (*sat)++; return INT32_MAX; }
  if (v < INT32_MIN) { if (sat) (*sat)++; return INT32_MIN; }
  return (q16_t)v;
}

/* v / divisor, rounded to the nearest. The divisor must be positive. */
static int64_t rounded(int64_t v, int64_t divisor) {
  int64_t whole = v / divisor, rest = v % divisor;
  if (rest >= divisor - rest) whole++;
  else if (-rest >= divisor + rest) whole--;
  return whole;
}

q16_t q16_add(q16_t a, q16_t b, uint32_t *s) { return fit((int64_t)a + b, s); }
q16_t q16_sub(q16_t a, q16_t b, uint32_t *s) { return fit((int64_t)a - b, s); }
q16_t q16_mul(q16_t a, q16_t b, uint32_t *s) { return fit(rounded((int64_t)a * b, Q16_ONE), s); }

bool q16_div(q16_t a, q16_t b, q16_t *out, uint32_t *s) {
  int64_t n = (int64_t)a * Q16_ONE, d = b;
  if (!b || !out) return false;
  if (d < 0) { n = -n; d = -d; }
  *out = fit(rounded(n, d), s);
  return true;
}

/* Half of a * b + c * d, so that it always fits in 64 bits. */
static int64_t half_sum(q16_t a, q16_t b, q16_t c, q16_t d) { return (int64_t)a * b / 2 + (int64_t)c * d / 2; }
static int64_t half_det(const q16_mat2_t *m) { return (int64_t)m->a[0][0] * m->a[1][1] / 2 - (int64_t)m->a[0][1] * m->a[1][0] / 2; }

q16_t q16_mul_add(q16_t a, q16_t b, q16_t c, q16_t d, uint32_t *s) { return fit(rounded(half_sum(a, b, c, d), Q16_ONE / 2), s); }

/* num / den as Q16.16, for 64-bit values: the whole part, then sixteen fraction bits one at a time. */
static q16_t ratio(int64_t num, int64_t den, uint32_t *s) {
  bool negative = (num < 0) != (den < 0);
  uint64_t n = num < 0 ? 0u - (uint64_t)num : (uint64_t)num, d = den < 0 ? 0u - (uint64_t)den : (uint64_t)den;
  uint64_t q = n / d, rest = n % d;
  if (q > INT32_MAX) q = INT32_MAX; /* far too large; fit() reports it below */
  for (int bit = 0; bit < 16; bit++) {
    rest *= 2;
    q = q * 2 + (rest >= d);
    if (rest >= d) rest -= d;
  }
  if (rest * 2 >= d) q++;
  return fit(negative ? -(int64_t)q : (int64_t)q, s);
}

bool q16_mat2_inverse(const q16_mat2_t *m, q16_mat2_t *o, uint32_t *s) {
  uint32_t lost = 0;
  int64_t det = half_det(m);
  q16_mat2_t r;
  if (!det) return false;
  r.a[0][0] = ratio((int64_t)m->a[1][1] * (Q16_ONE / 2), det, &lost);
  r.a[0][1] = ratio(-(int64_t)m->a[0][1] * (Q16_ONE / 2), det, &lost);
  r.a[1][0] = ratio(-(int64_t)m->a[1][0] * (Q16_ONE / 2), det, &lost);
  r.a[1][1] = ratio((int64_t)m->a[0][0] * (Q16_ONE / 2), det, &lost);
  if (s) *s += lost;
  if (lost) return false;
  *o = r;
  return true;
}

static q16_mat2_t multiply(q16_mat2_t a, q16_mat2_t b, uint32_t *s) {
  q16_mat2_t o;
  for (unsigned i = 0; i < 2; i++) for (unsigned j = 0; j < 2; j++)
    o.a[i][j] = q16_mul_add(a.a[i][0], b.a[0][j], a.a[i][1], b.a[1][j], s);
  return o;
}

static q16_mat2_t add(q16_mat2_t a, q16_mat2_t b, uint32_t *s) {
  for (unsigned i = 0; i < 2; i++) for (unsigned j = 0; j < 2; j++) a.a[i][j] = q16_add(a.a[i][j], b.a[i][j], s);
  return a;
}

static q16_mat2_t transpose(q16_mat2_t a) {
  q16_t t = a.a[0][1];
  a.a[0][1] = a.a[1][0];
  a.a[1][0] = t;
  return a;
}

void q16_ekf_init(q16_ekf_t *e) {
  memset(e, 0, sizeof *e);
  e->p.a[0][0] = Q16_FROM_INT(100);
  e->p.a[1][1] = Q16_FROM_INT(25);
  e->q.a[0][0] = e->q.a[1][1] = Q16_FROM_INT(1);
  e->r.a[0][0] = e->r.a[1][1] = Q16_FROM_INT(4);
}

void q16_ekf_init_at(q16_ekf_t *e, q16_t offset) {
  q16_ekf_init(e);
  e->x[0] = offset;
}

bool q16_ekf_step(q16_ekf_t *e, q16_t z0, q16_t z1) {
  const q16_mat2_t f = {{{Q16_ONE, Q16_ONE}, {0, Q16_ONE}}};
  uint32_t lost = 0, *s = &lost;
  q16_t xp[2], x[2], residual[2];
  q16_mat2_t h, p, ph, cov, gain, keep;
  int64_t det;

  /* Predict. */
  xp[0] = q16_add(e->x[0], e->x[1], s);
  xp[1] = e->x[1];
  p = add(multiply(multiply(f, e->p, s), transpose(f), s), e->q, s);

  /* What the two channels should read, and how that changes with the state. The square is divided before it
   * is stored, so that it fits. */
  h.a[0][0] = Q16_ONE; h.a[0][1] = 0;
  h.a[1][0] = (q16_t)rounded(xp[0], Q16_EKF_CURVE / 2); h.a[1][1] = Q16_ONE;
  residual[0] = q16_sub(z0, xp[0], s);
  residual[1] = q16_sub(z1, q16_add(xp[1], fit(rounded((int64_t)xp[0] * xp[0], (int64_t)Q16_ONE * Q16_EKF_CURVE), s), s), s);

  /* Gain = P H' / S. Dividing by the determinant last keeps the small entries exact. */
  ph = multiply(p, transpose(h), s);
  cov = add(multiply(h, ph, s), e->r, s);
  det = half_det(&cov);
  if (det <= 0) { e->saturations += lost; return false; }
  for (unsigned i = 0; i < 2; i++) {
    gain.a[i][0] = ratio(half_sum(ph.a[i][0], cov.a[1][1], ph.a[i][1], cov.a[1][0] == INT32_MIN ? INT32_MAX : -cov.a[1][0]), det, s);
    gain.a[i][1] = ratio(half_sum(ph.a[i][1], cov.a[0][0], ph.a[i][0], cov.a[0][1] == INT32_MIN ? INT32_MAX : -cov.a[0][1]), det, s);
  }

  /* Correct, with the covariance in Joseph form and made symmetric again after rounding. */
  for (unsigned i = 0; i < 2; i++) x[i] = q16_add(xp[i], q16_mul_add(gain.a[i][0], residual[0], gain.a[i][1], residual[1], s), s);
  keep = multiply(gain, h, s);
  for (unsigned i = 0; i < 2; i++) for (unsigned j = 0; j < 2; j++)
    keep.a[i][j] = q16_sub(i == j ? Q16_ONE : 0, keep.a[i][j], s);
  p = add(multiply(multiply(keep, p, s), transpose(keep), s), multiply(multiply(gain, e->r, s), transpose(gain), s), s);
  p.a[0][1] = p.a[1][0] = (q16_t)(((int64_t)p.a[0][1] + p.a[1][0]) / 2);

  e->saturations += lost;
  if (lost) return false;
  e->x[0] = x[0]; e->x[1] = x[1];
  e->p = p;
  return true;
}
