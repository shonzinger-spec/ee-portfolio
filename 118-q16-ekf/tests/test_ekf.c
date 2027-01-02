#include "q16_ekf.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static double real(q16_t v) { return v / 65536.0; }
static q16_t q16(double v) { return (q16_t)lround(v * 65536.0); }
static uint64_t state = 1;
static uint32_t word(void) { state = state * 6364136223846793005u + 1442695040888963407u; return (uint32_t)(state >> 32); }
static double noise(void) { double s = 0; for (int i = 0; i < 12; i++) s += word() / 4294967296.0; return s - 6; }

static q16_t limited(double v, uint32_t *sat) {
  v = round(v);
  if (v > INT32_MAX) { (*sat)++; return INT32_MAX; }
  if (v < INT32_MIN) { (*sat)++; return INT32_MIN; }
  return (q16_t)v;
}

/* Every operation against floating point, for numbers of all sizes. */
static void arithmetic(void) {
  const q16_t edge[] = {INT32_MIN, INT32_MIN + 1, -Q16_ONE, -32769, -32768, -1, 0, 1, 32767, 32768, Q16_ONE, INT32_MAX};
  for (int i = 0; i < 200000; i++) {
    q16_t v[4], got;
    uint32_t s = 0, want = 0;
    for (int k = 0; k < 4; k++) v[k] = i < 5000 ? edge[word() % 12] : (q16_t)word() >> (word() % 31);
    CHECK(q16_add(v[0], v[1], &s) == limited((double)v[0] + v[1], &want) && s == want);
    CHECK(q16_sub(v[0], v[1], &s) == limited((double)v[0] - v[1], &want) && s == want);
    got = q16_mul(v[0], v[1], &s);
    CHECK(got == limited((double)v[0] * v[1] / 65536, &want) && s == want);
    got = q16_mul_add(v[0], v[1], v[2], v[3], &s);
    double sum = ((double)v[0] * v[1] + (double)v[2] * v[3]) / 65536;
    CHECK(fabs((double)got - fmin(fmax(sum, INT32_MIN), INT32_MAX)) <= 0.5001);
    if (v[1]) {
      s = want = 0;
      CHECK(q16_div(v[0], v[1], &got, &s));
      CHECK(got == limited((double)v[0] * 65536 / v[1], &want) && s == want);
    }
  }
  q16_t x;
  CHECK(!q16_div(Q16_ONE, 0, &x, NULL) && !q16_div(1, 1, NULL, NULL));
  CHECK(q16_add(INT32_MAX, 1, NULL) == INT32_MAX);
}

static void inverse(void) {
  unsigned done = 0;
  for (int i = 0; i < 50000; i++) {
    q16_mat2_t m, o;
    uint32_t s = 0;
    double a[4], det;
    for (int k = 0; k < 4; k++) m.a[k / 2][k % 2] = (q16_t)word() >> (word() % 24);
    for (int k = 0; k < 4; k++) a[k] = m.a[k / 2][k % 2];
    det = a[0] * a[3] - a[1] * a[2];
    if (fabs(det) < 1e6) continue; /* halving the products could matter here */
    double want[4] = {a[3] / det, -a[1] / det, -a[2] / det, a[0] / det};
    bool fits = true;
    for (int k = 0; k < 4; k++) fits &= fabs(want[k]) * 4294967296.0 < 2147480000.0;
    if (!fits) continue;
    CHECK(q16_mat2_inverse(&m, &o, &s) && s == 0);
    for (int k = 0; k < 4; k++) CHECK(fabs(o.a[k / 2][k % 2] - want[k] * 4294967296.0) <= 0.51 + 4 * fabs(want[k]) * 4294967296.0 / fabs(det));
    done++;
  }
  CHECK(done > 20000);
  q16_mat2_t o = {{{5, 5}, {5, 5}}}, before = o;
  uint32_t s = 0;
  CHECK(!q16_mat2_inverse(&(q16_mat2_t){{{Q16_ONE, 2 * Q16_ONE}, {2 * Q16_ONE, 4 * Q16_ONE}}}, &o, &s) && s == 0);
  CHECK(!q16_mat2_inverse(&(q16_mat2_t){{{2, 0}, {0, 2}}}, &o, &s) && s > 0); /* exists, but is 32768 */
  CHECK(!memcmp(&o, &before, sizeof o));
}

/* The same filter in floating point, with the gain and covariance written out. */
typedef struct { double x[2], p00, p01, p11, q, r; } oracle_t;
static void oracle_step(oracle_t *e, double z0, double z1) {
  double x0 = e->x[0] + e->x[1], x1 = e->x[1];
  double a = e->p00 + 2 * e->p01 + e->p11 + e->q, b = e->p01 + e->p11, c = e->p11 + e->q;
  double g = 2 * x0 / 4096, u = a * g + b, w = b * g + c; /* P H' = [a u; b w] */
  double s00 = a + e->r, s01 = u, s11 = g * u + w + e->r, det = s00 * s11 - s01 * s01;
  double k00 = (a * s11 - u * s01) / det, k01 = (u * s00 - a * s01) / det;
  double k10 = (b * s11 - w * s01) / det, k11 = (w * s00 - b * s01) / det;
  double r0 = z0 - x0, r1 = z1 - x1 - x0 * x0 / 4096;
  e->x[0] = x0 + k00 * r0 + k01 * r1;
  e->x[1] = x1 + k10 * r0 + k11 * r1;
  e->p00 = a - k00 * a - k01 * u; e->p01 = b - k00 * b - k01 * w; e->p11 = c - k10 * b - k11 * w;
}

static void follow(double start, double drift, bool from_reading, double tolerance) {
  q16_ekf_t e;
  oracle_t f = {{0, 0}, 100, 0, 25, 1, 4};
  double worst = 0, worst_p = 0, error = 0;
  for (int i = 0; i < 1000; i++) {
    double truth = start + drift * i, z0 = truth + 0.5 * noise(), z1 = drift + truth * truth / 4096 + 0.5 * noise();
    if (!i) {
      q16_ekf_init(&e);
      if (from_reading) { q16_ekf_init_at(&e, q16(z0)); f.x[0] = real(q16(z0)); }
    }
    CHECK(q16_ekf_step(&e, q16(z0), q16(z1)));
    oracle_step(&f, real(q16(z0)), real(q16(z1)));
    worst = fmax(worst, fmax(fabs(real(e.x[0]) - f.x[0]), fabs(real(e.x[1]) - f.x[1])));
    worst_p = fmax(worst_p, fmax(fabs(real(e.p.a[0][0]) - f.p00), fmax(fabs(real(e.p.a[0][1]) - f.p01), fabs(real(e.p.a[1][1]) - f.p11))));
    CHECK(e.p.a[0][1] == e.p.a[1][0] && e.p.a[0][0] > 0 && e.p.a[1][1] > 0);
    CHECK((double)e.p.a[0][0] * e.p.a[1][1] > (double)e.p.a[0][1] * e.p.a[1][0]);
    if (i > 100) error = fmax(error, fabs(real(e.x[0]) - truth));
  }
  printf("offset %8.0f uV: at most %.5f uV from floating point, %.2f uV from the truth\n", start, worst, error);
  CHECK(worst < tolerance && worst_p < 0.001 && error < 1.5 && e.saturations == 0);
}

static void out_of_range_is_refused(void) {
  q16_ekf_t e, before;
  q16_ekf_init_at(&e, q16(11000));
  e.x[1] = q16(1);
  CHECK(q16_ekf_step(&e, q16(11001), q16(1 + 11001.0 * 11001 / 4096)));
  e.x[0] = q16(12000); /* the second channel would read 35156 */
  before = e;
  CHECK(!q16_ekf_step(&e, q16(12000), INT32_MAX) && e.saturations > 0);
  before.saturations = e.saturations;
  CHECK(!memcmp(&e, &before, sizeof e)); /* nothing but the count has changed */
  CHECK(!q16_ekf_step(&e, q16(12000), INT32_MAX) && e.saturations == 2 * before.saturations);
  q16_ekf_init(&e);
  memset(&e.r, 0, sizeof e.r); memset(&e.p, 0, sizeof e.p); memset(&e.q, 0, sizeof e.q);
  before = e;
  CHECK(!q16_ekf_step(&e, 0, 0) && !memcmp(&e, &before, sizeof e)); /* no inverse */
}

static void published_example(void) {
  q16_ekf_t e;
  q16_ekf_init(&e);
  double truth = 0;
  for (int i = 0; i < 100; i++) {
    truth = 20 + 0.25 * i;
    CHECK(q16_ekf_step(&e, q16(truth + (i % 4 == 0 ? 0.25 : i % 4 == 2 ? -0.25 : 0)), q16(0.25 + truth * truth / 4096 + (i % 5 == 0 ? 0.125 : 0))));
  }
  CHECK(fabs(real(e.x[0]) - truth) < 0.5 && fabs(real(e.x[1]) - 0.25) < 0.05 && e.saturations == 0);
}

int main(void) {
  arithmetic();
  inverse();
  follow(20, 0.25, false, 0.001);
  follow(-300, 0.1, false, 0.005);
  follow(1000, -0.5, false, 0.02);
  follow(1000, -0.5, true, 0.005);
  follow(-11000, 0.5, true, 0.01);
  follow(11000, 0.4, true, 0.01);
  out_of_range_is_refused();
  published_example();
  puts("PASS: Q16.16 arithmetic, matrix inverse and filter against floating point");
  return 0;
}
