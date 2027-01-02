#ifndef Q16_EKF_H
#define Q16_EKF_H
#include <stdbool.h>
#include <stdint.h>
typedef int32_t q16_t;
#define Q16_ONE ((q16_t)65536)
#define Q16_FROM_INT(x) ((q16_t)((x) * 65536))
#define Q16_EKF_CURVE 4096 /* second channel: drift + offset^2 / 4096 */

typedef struct { q16_t a[2][2]; } q16_mat2_t;

typedef struct {
  q16_t x[2];          /* offset (uV), drift (uV per sample) */
  q16_mat2_t p, q, r;  /* covariance of the state, of the process and of the two measurements */
  uint32_t saturations; /* results that did not fit, over the whole life of the filter */
} q16_ekf_t;

/* Each of these counts a result that does not fit and returns the nearest limit. */
q16_t q16_add(q16_t a, q16_t b, uint32_t *sat);
q16_t q16_sub(q16_t a, q16_t b, uint32_t *sat);
q16_t q16_mul(q16_t a, q16_t b, uint32_t *sat);
bool q16_div(q16_t a, q16_t b, q16_t *out, uint32_t *sat);
/* a * b + c * d, rounded once. */
q16_t q16_mul_add(q16_t a, q16_t b, q16_t c, q16_t d, uint32_t *sat);
/* False if there is no inverse or it does not fit. */
bool q16_mat2_inverse(const q16_mat2_t *m, q16_mat2_t *inverse, uint32_t *sat);

void q16_ekf_init(q16_ekf_t *e);
/* As above, but starts at the first offset reading. Needed for offsets of more than a few thousand microvolts. */
void q16_ekf_init_at(q16_ekf_t *e, q16_t offset_uv);
/* False if something did not fit or the matrix has no inverse. The estimate is then left as it was. */
bool q16_ekf_step(q16_ekf_t *e, q16_t z0_uv, q16_t z1_uv);
#endif
