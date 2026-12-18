// Single producer (interrupt) and single consumer (foreground).
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
enum { HALF=8, CAP=8, HT=1, TC=2 };
typedef struct { volatile uint32_t status, clear, control; } DMARegs;
typedef struct { uint32_t serial; uint16_t adc[HALF]; } Packet;
static DMARegs regs;
static uint16_t buffer[HALF*2];
static Packet slots[CAP];
static atomic_uint tail, head;
static unsigned dropped, serial;

static void snapshot(const uint16_t *source) {
    unsigned n=atomic_load_explicit(&head,memory_order_relaxed);
    unsigned seq=serial++;
    if(n-atomic_load_explicit(&tail,memory_order_acquire)>=CAP) {
        dropped++;
        return;
    }
    Packet *p=&slots[n%CAP];
    p->serial=seq;
    memcpy(p->adc,source,sizeof p->adc);
    atomic_store_explicit(&head,n+1,memory_order_release);
}

static void dma_irq(void) {
    uint32_t flags=regs.status & regs.control;
    regs.clear=flags;
    regs.status&=~flags; // host emulation of write-one-to-clear
    if(flags&HT) snapshot(buffer);
    if(flags&TC) snapshot(buffer+HALF);
}

static int consume(Packet *p) {
    unsigned n=atomic_load_explicit(&tail,memory_order_relaxed);
    if(n==atomic_load_explicit(&head,memory_order_acquire)) return 0;
    *p=slots[n%CAP];
    atomic_store_explicit(&tail,n+1,memory_order_release);
    return 1;
}

int main(void) {
    regs.control=HT|TC;
    Packet p;
    unsigned received=0, previous=0;
    assert(!consume(&p));
    for(unsigned t=0;t<180;t++) {
        if(t<160) {
            unsigned offset=(t%2)*HALF;
            for(unsigned j=0;j<HALF;j++) buffer[offset+j]=t*HALF+j;
            regs.status|=offset?TC:HT;
            dma_irq(); dma_irq(); // duplicate entry must be harmless
        }
        unsigned budget=t>=160?1:(t%40<12?0:2);
        for(unsigned j=0;j<budget && consume(&p);j++) {
            assert(!received || p.serial>previous);
            for(unsigned k=0;k<HALF;k++) assert(p.adc[k]==p.serial*HALF+k);
            previous=p.serial;
            received++;
        }
        assert(head-tail<=CAP);
        printf("%u,%u,%u\n",t,head-tail,dropped);
    }
    assert(received==140 && dropped==20 && serial==160 && head==tail);
}
