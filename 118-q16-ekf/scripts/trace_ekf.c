/* Host trace driver: replays the 100-step scenario from tests/test_ekf.c through the
 * project's q16_ekf_step() and prints one CSV row per update (values in microvolts). */
#include "q16_ekf.h"
#include <stdio.h>
static q16_t integer(int32_t v){return (q16_t)(v*65536);}
static double f(q16_t v){return (double)v/65536.0;}
int main(void){
  q16_ekf_t e; uint32_t sat=0; q16_t truth0=integer(20), truth1=Q16_ONE/4;
  q16_ekf_init(&e);
  puts("k,truth_offset,truth_drift,z0,z1,est_offset,est_drift,saturations");
  for(int i=0;i<100;i++){
    q16_t qx=q16_add(truth0,q16_mul(truth1,integer(i),&sat),&sat),square=q16_mul(qx,qx,&sat),nonlinear,z0,z1;
    if(!q16_div(square,integer(4096),&nonlinear,&sat)) return 1;
    z0=qx+((i%4==0)?Q16_ONE/4:((i%4==2)?-Q16_ONE/4:0));
    z1=truth1+nonlinear+((i%5==0)?Q16_ONE/8:0);
    if(!q16_ekf_step(&e,z0,z1)) return 2;
    printf("%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%u\n",i,f(qx),f(truth1),f(z0),f(z1),f(e.x[0]),f(e.x[1]),e.saturations);
  }
  return 0;}
