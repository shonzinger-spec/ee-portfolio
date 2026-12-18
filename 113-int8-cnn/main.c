#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include "weights.h"

// 14 products of signed bytes fit comfortably in int32_t.
static int8_t quantize(int32_t sum) {
    int32_t magnitude=(sum<0 ? -sum : sum);
    int32_t value=(magnitude+16)>>5;
    if(value>127) value=127;
    return (int8_t)(sum<0 ? -value : value);
}
static int8_t dot(const int8_t *x,const int8_t *w,int n) {
    int32_t acc=0;
    for(int i=0;i<n;i++) acc+=(int32_t)x[i]*w[i];
    return quantize(acc);
}
static int8_t relu(int8_t x) { return x>0 ? x : 0; }
static void conv(const int8_t x[16],int8_t h[2][14]) {
    for(int k=0;k<2;k++)
        for(int j=0;j<14;j++) h[k][j]=relu(dot(x+j,filters[k],3));
}
static void pool(int8_t h[2][14],int8_t p[14]) {
    for(int k=0;k<2;k++)
        for(int j=0;j<7;j++) {
            int8_t *v=&h[k][2*j];
            p[k*7+j]=v[0]>v[1] ? v[0] : v[1];
        }
}
static void predict(const int8_t x[16],int8_t logits[2]) {
    int8_t h[2][14],p[14];
    conv(x,h);
    pool(h,p);
    for(int k=0;k<2;k++) logits[k]=dot(p,head[k],14);
}
int main(void) {
    assert(quantize(5000)==127 && quantize(-5000)==-127);
    assert(quantize(-16)==-1 && quantize(15)==0);
    int8_t x[16],z[2];
    for(int slope=-7;slope<=7;slope++) {
        for(int i=0;i<16;i++) x[i]=(i-8)*slope;
        predict(x,z);
        printf("%d,%d,%d\n",slope,z[0],z[1]);
        if(!slope) assert(!z[0] && !z[1]);
        else assert((z[0]-z[1])*slope>0);
    }
    uint32_t state=97;
    for(int trial=0;trial<200;trial++) {
        int slope=2*(trial%3)+3;
        if(trial%2) slope=-slope;
        for(int i=0;i<16;i++) {
            state=1664525u*state+1013904223u;
            x[i]=slope*(i-8)+(int)((state>>16)%5)-2;
        }
        predict(x,z);
        assert((z[0]-z[1])*slope>0);
    }
}
