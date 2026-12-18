// Two real host threads exchange fixed-width vectors using C11 SPSC ordering.
#include <assert.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <pthread.h>
#include <sched.h>
enum { CAP=16, WIDTH=16, N=100000 };
typedef struct { uint32_t v[WIDTH]; } Message;
typedef struct {
    _Alignas(64) atomic_uint head;
    _Alignas(64) atomic_uint tail;
    _Alignas(64) Message slots[CAP];
} Ring;
static Ring shared;
static int put(const Message *p) {
    unsigned h=atomic_load_explicit(&shared.head,memory_order_relaxed);
    if(h-atomic_load_explicit(&shared.tail,memory_order_acquire)>=CAP) return 0;
    shared.slots[h%CAP]=*p;
    atomic_store_explicit(&shared.head,h+1,memory_order_release);
    return 1;
}
static int get(Message *p) {
    unsigned t=atomic_load_explicit(&shared.tail,memory_order_relaxed);
    if(t==atomic_load_explicit(&shared.head,memory_order_acquire)) return 0;
    *p=shared.slots[t%CAP];
    atomic_store_explicit(&shared.tail,t+1,memory_order_release);
    return 1;
}
static Message make(unsigned seq) {
    Message m;
    for(unsigned j=0;j<WIDTH;j++) m.v[j]=seq*WIDTH+j;
    return m;
}
static void check(Message p,unsigned seq) {
    for(unsigned j=0;j<WIDTH;j++) assert(p.v[j]==seq*WIDTH+j);
}
static void *produce(void *arg) {
    (void)arg;
    for(unsigned n=0;n<N;n++) {
        Message m=make(n);
        while(!put(&m)) sched_yield();
    }
    return NULL;
}
int main(void) {
    assert(atomic_is_lock_free(&shared.head));
    // Deliberately wrap both unsigned counters during the repeatable schedule.
    shared.head=shared.tail=UINT32_MAX-30;
    Message p;
    unsigned sent=0,got=0,stalls=0;
    for(int tick=0;tick<180;tick++) {
        if(tick<160) {
            p=make(sent);
            if(put(&p)) sent++;
            else stalls++;
        }
        if(tick%32>=19 || tick>=160)
            for(int j=0;j<2 && get(&p);j++) check(p,got++);
        printf("%d,%u,%u\n",tick,shared.head-shared.tail,stalls);
    }
    assert(stalls>0 && sent==got && !get(&p));
    pthread_t thread;
    assert(pthread_create(&thread,NULL,produce,NULL)==0);
    for(unsigned i=0;i<N;i++) {
        while(!get(&p)) sched_yield();
        check(p,i);
    }
    assert(pthread_join(thread,NULL)==0 && !get(&p));
}
