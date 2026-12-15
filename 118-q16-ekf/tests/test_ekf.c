#include "q16_ekf.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static q16_t integer(int32_t v){return (q16_t)(v*65536);}
int main(void){q16_ekf_t e;q16_mat2_t m={{{integer(4),integer(1)},{integer(1),integer(3)}}},inv;uint32_t sat=0;q16_t x,truth0=integer(20),truth1=Q16_ONE/4;int i;
 assert(q16_mat2_inverse(&m,&inv,&sat));x=q16_add(q16_mul(m.a[0][0],inv.a[0][0],&sat),q16_mul(m.a[0][1],inv.a[1][0],&sat),&sat);assert(x>Q16_ONE-4&&x<Q16_ONE+4);
 q16_mat2_t singular={{{integer(1),integer(2)},{integer(2),integer(4)}}};assert(!q16_mat2_inverse(&singular,&inv,&sat));
 q16_ekf_init(&e);
 q16_t quotient=0;assert(!q16_div(Q16_ONE,0,&quotient,&sat));assert(q16_add(INT32_MAX,1,&sat)==INT32_MAX&&sat>0);sat=0;
 for(i=0;i<100;i++){
   q16_t qx=q16_add(truth0,q16_mul(truth1,integer(i),&sat),&sat),square=q16_mul(qx,qx,&sat),nonlinear,z0,z1;
   assert(q16_div(square,integer(4096),&nonlinear,&sat));
   z0=qx+((i%4==0)?Q16_ONE/4:((i%4==2)?-Q16_ONE/4:0));
   z1=truth1+nonlinear+((i%5==0)?Q16_ONE/8:0);
   assert(q16_ekf_step(&e,z0,z1));
 }
 q16_t expected0=q16_add(truth0,q16_mul(truth1,integer(99),&sat),&sat);
 assert(llabs((long long)e.x[0]-expected0)<2LL*Q16_ONE);
 assert(llabs((long long)e.x[1]-truth1)<Q16_ONE/20);
 assert(e.saturations==0);
 puts("PASS: Q16.16 matrix inverse and 100 microvolt-scale EKF updates");return 0;}
