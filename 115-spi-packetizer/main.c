// Byte-at-a-time SPI model. Frame = flag, escaped(seq,payload,sum), flag.
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { FLAG=0x7e, ESC=0x7d, SIZE=4096, CAP=256 };
typedef struct {
    uint8_t content[SIZE+2];
    size_t len;
    int active,escaped,discard;
    uint8_t expected;
    unsigned accepted,bad,missing;
} Receiver;
static Receiver rx;
static uint8_t ring[CAP], payload[SIZE];
static unsigned wr,rd;
static void finish(void) {
    if(rx.discard || rx.escaped || rx.len<2) { rx.bad++; return; }
    uint8_t sum=0;
    for(size_t i=0;i<rx.len;i++) sum+=rx.content[i];
    if(sum) { rx.bad++; return; }
    uint8_t seq=rx.content[0];
    rx.missing+=(uint8_t)(seq-rx.expected);
    rx.expected=(uint8_t)(seq+1);
    rx.accepted++;
    // Test sink compares all decoded bytes, including escaped delimiter values.
    assert(rx.len==SIZE+2 && !memcmp(rx.content+1,payload,SIZE));
}
static void feed(uint8_t byte) {
    if(byte==FLAG) {
        if(rx.active && (rx.len || rx.discard || rx.escaped)) finish();
        rx.active=1; rx.len=0; rx.escaped=0; rx.discard=0;
    } else if(rx.active && !rx.discard) {
        if(rx.escaped) { byte^=0x20; rx.escaped=0; }
        else if(byte==ESC) { rx.escaped=1; return; }
        if(rx.len>=sizeof rx.content) rx.discard=1;
        else rx.content[rx.len++]=byte;
    }
}
static int enqueue(uint8_t b) {
    if(wr-rd==CAP) return 0;
    ring[wr++%CAP]=b;
    return 1;
}
static void drain(unsigned budget) {
    while(budget-- && rd!=wr) feed(ring[rd++%CAP]);
}
static void send(uint8_t b) {
    if(!enqueue(b)) { drain(83); assert(enqueue(b)); }
}
static void stuff(uint8_t b) {
    if(b==FLAG || b==ESC) { send(ESC); b^=0x20; }
    send(b);
}
static void frame(uint8_t seq,int damaged) {
    send(FLAG); stuff(seq);
    uint8_t sum=seq;
    for(unsigned j=0;j<SIZE;j++) {
        sum+=payload[j];
        stuff(payload[j]^(damaged && j==12));
    }
    stuff((uint8_t)-sum); send(FLAG);
}
int main(void) {
    for(unsigned i=0;i<SIZE;i++) payload[i]=(uint8_t)i;
    for(unsigned seq=0;seq<60;seq++) {
        if(seq!=11 && seq!=33) frame(seq,seq%10==3);
        if(seq==15) { send(FLAG); send(ESC); send(FLAG); }
        if(seq==30) {
            send(FLAG);
            for(int i=0;i<SIZE+4;i++) send(1);
            send(FLAG);
        }
        drain(CAP);
        printf("%u,%u,%u\n",seq,rx.accepted,rx.missing);
    }
    assert(rx.accepted==53 && rx.bad==7 && rx.missing==7 && rx.expected==60);
}
