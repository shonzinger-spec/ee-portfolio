#include "profiler.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint32_t cycles;static uint32_t read_cycles(void *ctx){(void)ctx;return cycles;}
int main(void){profiler_t p;uint8_t stack[64],out;char report[512];size_t n=0;prof_task_desc_t d={7,"sensor",stack,sizeof stack};
 prof_stack_prepare(stack,sizeof stack);prof_init(&p,read_cycles,NULL);assert(prof_register_task(&p,&d));assert(!prof_register_task(&p,&d));
 cycles=0xFFFFFFF0u;prof_switch_in(&p,7);cycles=0x10u;prof_switch_out(&p);assert(p.tasks[0].last_cycles==32u&&p.tasks[0].total_cycles==32u&&p.tasks[0].max_slice_cycles==32u);
 stack[24]=0;prof_sample_stack(&p,7);assert(p.tasks[0].min_free_bytes==20&&!p.tasks[0].overflow);stack[2]=0;prof_sample_stack(&p,7);assert(p.tasks[0].overflow);
 assert(prof_emit_report(&p)>0);while(prof_uart_pop(&p,&out)&&n<sizeof report-1)report[n++]=(char)out;report[n]='\0';assert(strstr(report,"sensor,7,32,32,32,20,1")!=NULL);assert(strstr(report,"total_cycles")!=NULL);
 assert(!prof_uart_pop(&p,&out));for(int i=0;i<30;i++)prof_emit_report(&p);assert(p.uart.dropped>0);
 puts("PASS: cycle accounting, stack watermark, overflow alarm, UART ring");return 0;}
