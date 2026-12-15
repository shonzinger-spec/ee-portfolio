#include "q16_ekf.h"
#include <limits.h>
#include <string.h>
#define Q16_QUADRATIC_SCALE 4096
static q16_t sat64(int64_t v,uint32_t *sat){if(v>INT32_MAX){if(sat)(*sat)++;return INT32_MAX;}if(v<INT32_MIN){if(sat)(*sat)++;return INT32_MIN;}return(q16_t)v;}
q16_t q16_add(q16_t a,q16_t b,uint32_t *s){return sat64((int64_t)a+b,s);}
q16_t q16_sub(q16_t a,q16_t b,uint32_t *s){return sat64((int64_t)a-b,s);}
q16_t q16_mul(q16_t a,q16_t b,uint32_t *s){int64_t p=(int64_t)a*b;int64_t rounded=p>=0?p+32768:p-32768;return sat64(rounded/65536,s);}
bool q16_div(q16_t a,q16_t b,q16_t *o,uint32_t *s){int64_t n;if(!b||!o)return false;n=(int64_t)a*65536;return (*o=sat64(n/b,s),true);}
static q16_mat2_t mmul(q16_mat2_t a,q16_mat2_t b,uint32_t *s){q16_mat2_t o={0};unsigned i,j,k;for(i=0;i<2;i++)for(j=0;j<2;j++)for(k=0;k<2;k++)o.a[i][j]=q16_add(o.a[i][j],q16_mul(a.a[i][k],b.a[k][j],s),s);return o;}
static q16_mat2_t trans(q16_mat2_t a){q16_mat2_t o;unsigned i,j;for(i=0;i<2;i++)for(j=0;j<2;j++)o.a[i][j]=a.a[j][i];return o;}
bool q16_mat2_inverse(const q16_mat2_t *m,q16_mat2_t *o,uint32_t *s){q16_t ad=q16_mul(m->a[0][0],m->a[1][1],s),bc=q16_mul(m->a[0][1],m->a[1][0],s),det=q16_sub(ad,bc,s),v;if(det==0)return false;if(!q16_div(m->a[1][1],det,&v,s))return false;o->a[0][0]=v;if(!q16_div(q16_sub(0,m->a[0][1],s),det,&v,s))return false;o->a[0][1]=v;if(!q16_div(q16_sub(0,m->a[1][0],s),det,&v,s))return false;o->a[1][0]=v;if(!q16_div(m->a[0][0],det,&v,s))return false;o->a[1][1]=v;return true;}
static q16_t qint(int32_t x){return(q16_t)(x*65536);}
void q16_ekf_init(q16_ekf_t *e){memset(e,0,sizeof *e);e->p.a[0][0]=qint(100);e->p.a[1][1]=qint(25);e->q.a[0][0]=qint(1);e->q.a[1][1]=qint(1);e->r.a[0][0]=qint(4);e->r.a[1][1]=qint(4);}
bool q16_ekf_step(q16_ekf_t *e,q16_t z0,q16_t z1){uint32_t *s=&e->saturations;q16_mat2_t f={{{Q16_ONE,Q16_ONE},{0,Q16_ONE}}},h,ht,pp,ss,si,k,ident={{{Q16_ONE,0},{0,Q16_ONE}}},a,at,kr; q16_t xp[2],hx[2],res[2],tmp;unsigned i,j;
  xp[0]=q16_add(e->x[0],e->x[1],s);xp[1]=e->x[1];pp=mmul(mmul(f,e->p,s),trans(f),s);for(i=0;i<2;i++)for(j=0;j<2;j++)pp.a[i][j]=q16_add(pp.a[i][j],e->q.a[i][j],s);
  h.a[0][0]=Q16_ONE;h.a[0][1]=0;h.a[1][0]=0;
  q16_t denom=qint(Q16_QUADRATIC_SCALE),twox=q16_mul(qint(2),xp[0],s);if(!q16_div(twox,denom,&h.a[1][0],s))return false;h.a[1][1]=Q16_ONE;
  hx[0]=xp[0];tmp=q16_mul(xp[0],xp[0],s);if(!q16_div(tmp,denom,&tmp,s))return false;hx[1]=q16_add(xp[1],tmp,s);res[0]=q16_sub(z0,hx[0],s);res[1]=q16_sub(z1,hx[1],s);
  ht=trans(h);ss=mmul(mmul(h,pp,s),ht,s);for(i=0;i<2;i++)for(j=0;j<2;j++)ss.a[i][j]=q16_add(ss.a[i][j],e->r.a[i][j],s);if(!q16_mat2_inverse(&ss,&si,s))return false;k=mmul(mmul(pp,ht,s),si,s);
  for(i=0;i<2;i++){tmp=q16_add(q16_mul(k.a[i][0],res[0],s),q16_mul(k.a[i][1],res[1],s),s);e->x[i]=q16_add(xp[i],tmp,s);}
  a=ident;for(i=0;i<2;i++)for(j=0;j<2;j++)a.a[i][j]=q16_sub(a.a[i][j],mmul(k,h,s).a[i][j],s);at=trans(a);kr=mmul(mmul(k,e->r,s),trans(k),s);e->p=mmul(mmul(a,pp,s),at,s);for(i=0;i<2;i++)for(j=0;j<2;j++)e->p.a[i][j]=q16_add(e->p.a[i][j],kr.a[i][j],s);
  // Enforce covariance symmetry after fixed-point rounding.
  tmp=(q16_t)(((int64_t)e->p.a[0][1]+e->p.a[1][0])/2);e->p.a[0][1]=tmp;e->p.a[1][0]=tmp;(void)at;return true;
}
