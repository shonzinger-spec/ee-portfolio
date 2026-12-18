// Host model with one ingress writer and one egress reader per queue.
#include <assert.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
enum { INVALID=-1, BULK, VOICE, CAP=32, RATE=384, BURST=1536 };
typedef struct { unsigned length,serial; } Descriptor;
typedef struct { atomic_uint head,tail; Descriptor slot[CAP]; } Ring;
static Ring q[2];
static unsigned tokens;
static unsigned be16(const uint8_t *p) { return (p[0]<<8)|p[1]; }
static int classify(const uint8_t *p,unsigned n) {
    if(n<14) return INVALID;
    unsigned type=be16(p+12),off=14;
    if(type==0x8100) {
        if(n<18) return INVALID;
        type=be16(p+16); off=18;
    }
    if(type!=0x0800 || n-off<20) return INVALID;
    p+=off;
    unsigned hdr=(p[0]&15)*4,total=be16(p+2);
    if((p[0]>>4)!=4 || hdr<20 || total>n-off || total<hdr) return INVALID;
    if(be16(p+6)&0x3fff) return INVALID;
    unsigned len=total-hdr;
    if(p[9]==17 && len>=8 && be16(p+hdr+4)==len)
        return (p[1]>>2)==46 ? VOICE : BULK;
    if(p[9]==6 && len>=20) {
        unsigned th=(p[hdr+12]>>4)*4;
        if(th>=20 && th<=len) return BULK;
    }
    return INVALID;
}
static int enqueue(Ring *r,Descriptor d) {
    unsigned h=atomic_load_explicit(&r->head,memory_order_relaxed);
    if(h-atomic_load_explicit(&r->tail,memory_order_acquire)==CAP) return 0;
    r->slot[h%CAP]=d;
    atomic_store_explicit(&r->head,h+1,memory_order_release);
    return 1;
}
static int schedule(Descriptor *out) {
    tokens+=RATE;
    if(tokens>BURST) tokens=BURST;
    for(int c=VOICE;c>=BULK;c--) {
        Ring *r=&q[c];
        unsigned t=atomic_load_explicit(&r->tail,memory_order_relaxed);
        if(t==atomic_load_explicit(&r->head,memory_order_acquire)) continue;
        Descriptor d=r->slot[t%CAP];
        if(c==BULK) {
            if(d.length>tokens) return INVALID;
            tokens-=d.length;
        }
        *out=d;
        atomic_store_explicit(&r->tail,t+1,memory_order_release);
        return c;
    }
    return INVALID;
}
static unsigned make(uint8_t *p,int voice,int tag) {
    memset(p,0,1024);
    unsigned off=tag?18:14;
    if(tag) p[12]=0x81;
    p[off-2]=8;
    p+=off;
    p[0]=0x45; p[1]=voice?46<<2:0;
    p[9]=voice?17:6;
    p[2]=voice?0:3; p[3]=voice?160:0;
    if(voice) p[25]=140;
    else p[32]=0x50;
    return off+be16(p+2);
}
static unsigned depth(int c) { return q[c].head-q[c].tail; }
int main(void) {
    uint8_t frame[1024];
    unsigned n=make(frame,1,1);
    for(unsigned j=0;j<n;j++) assert(classify(frame,j)==INVALID);
    frame[19]=0;
    assert(classify(frame,n)==BULK);
    frame[24]=0x20;
    assert(classify(frame,n)==INVALID);
    unsigned sent[2]={0},got[2]={0},dropped[2]={0},bulk_bytes=0;
    for(unsigned tick=0;tick<200;tick++) {
        for(int c=BULK;c<=VOICE;c++) {
            int arrivals=c==VOICE ? (tick<100 && tick%8==0)*3 : tick<80;
            while(arrivals--) {
                n=make(frame,c,tick%2);
                int queue=classify(frame,n);
                assert(queue==c);
                if(enqueue(&q[queue],(Descriptor){n,sent[c]})) sent[c]++;
                else dropped[c]++;
            }
        }
        Descriptor out;
        int urgent=depth(VOICE)>0;
        int actual=schedule(&out);
        if(urgent) assert(actual==VOICE);
        if(actual>=0) {
            assert(out.serial==got[actual]++);
            if(actual==BULK) bulk_bytes+=out.length;
        }
        assert(bulk_bytes<=(tick+1)*RATE && tokens<=BURST);
        printf("%u,%u,%u\n",tick,depth(VOICE),depth(BULK));
    }
    assert(sent[VOICE]==39 && !dropped[VOICE] && dropped[BULK]>0);
    assert(sent[VOICE]==got[VOICE] && sent[BULK]==got[BULK]);
    fprintf(stderr,"Served %u priority and %u bulk. Dropped %u bulk.\n",got[VOICE],got[BULK],dropped[BULK]);
}
