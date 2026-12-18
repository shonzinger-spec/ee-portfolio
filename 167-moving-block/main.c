// Synthetic offline experiment only. No field interface or train commands.
#include <stdio.h>
#include <assert.h>
#include <string.h>
typedef struct { double position, speed; } Train;
static const double step=0.1;
enum { DELAY=10 };
static double grade(double position,int hill) {
    return hill && position>=120 && position<330 ? -0.02 : 0;
}
static void advance(Train *p,int braking,int hill) {
    if(!braking) { p->position+=step*p->speed; return; }
    double decel=(p->speed>12 ? 0.85 : 1.0)+9.81*grade(p->position,hill);
    double dt=p->speed<step*decel ? p->speed/decel : step;
    p->position+=dt*(p->speed-0.5*decel*dt);
    p->speed=p->speed<=step*decel ? 0 : p->speed-dt*decel;
}
static double envelope(Train p,int hill) {
    double origin=p.position;
    // Include a sampling interval in addition to the modeled lag.
    for(int i=0;i<DELAY+1;i++) advance(&p,0,hill);
    for(int i=0;i<600 && p.speed>0;i++) advance(&p,1,hill);
    assert(p.speed==0);
    return p.position-origin+12;
}
int main(int argc,char **argv) {
    assert(argc==2);
    int hill=!strcmp(argv[1],"Hill");
    assert(hill || !strcmp(argv[1],"Flat"));
    Train p={0,20}, leader={390,0};
    Train test={0,10};
    // At 1 m/s², stopping from 10 m/s takes 50 m.
    double expected=50+11+12;
    assert(envelope(test,0)>expected-0.001 && envelope(test,0)<expected+0.001);
    assert(envelope(p,1)>envelope(p,0));
    int triggered=-1;
    for(int tick=0;tick<500;tick++) {
        double gap=leader.position-p.position;
        double required=envelope(p,hill);
        printf("%.1f,%.4f,%.4f\n",tick*step,gap,required);
        if(triggered<0 && gap<=required) triggered=tick;
        if(!p.speed) break;
        advance(&p,triggered>=0 && tick>=triggered+DELAY,hill);
    }
    assert(triggered>0 && p.speed==0 && leader.position-p.position>=11.99);
    fprintf(stderr,"Trigger %.1f s. Final gap %.3f m.\n",triggered*step,leader.position-p.position);
}
