#ifndef Q16_EKF_H
#define Q16_EKF_H
#include <stdbool.h>
#include <stdint.h>
typedef int32_t q16_t;
#define Q16_ONE ((q16_t)65536)
#define Q16_FROM_INT(x) ((q16_t)((x)*65536))
typedef struct { q16_t a[2][2]; } q16_mat2_t;
typedef struct { q16_t x[2]; q16_mat2_t p,q,r; uint32_t saturations; } q16_ekf_t;
q16_t q16_add(q16_t a,q16_t b,uint32_t *sat);
q16_t q16_sub(q16_t a,q16_t b,uint32_t *sat);
q16_t q16_mul(q16_t a,q16_t b,uint32_t *sat);
bool q16_div(q16_t a,q16_t b,q16_t *out,uint32_t *sat);
bool q16_mat2_inverse(const q16_mat2_t *m,q16_mat2_t *inverse,uint32_t *sat);
void q16_ekf_init(q16_ekf_t *e);
bool q16_ekf_step(q16_ekf_t *e,q16_t z0_uv,q16_t z1_uv);
#endif
