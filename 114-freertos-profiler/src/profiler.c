#include "profiler.h"
#include <stdio.h>
#include <string.h>

void prof_init(profiler_t *p,prof_cycle_reader_t reader,void *ctx){memset(p,0,sizeof *p);p->current=-1;p->read_cycles=reader;p->clock_context=ctx;}
void prof_stack_prepare(uint8_t *stack,size_t bytes){if(stack&&bytes>=4){memset(stack,PROF_STACK_FILL,bytes);memset(stack,PROF_STACK_GUARD,4);}}
bool prof_register_task(profiler_t *p,const prof_task_desc_t *d){size_t i;if(!p||!d||!d->name||!d->stack||d->stack_bytes<sizeof(uint32_t)||p->task_count>=PROF_MAX_TASKS)return false;for(i=0;i<p->task_count;i++)if(p->tasks[i].id==d->id)return false;prof_task_stats_t *s=&p->tasks[p->task_count++];memset(s,0,sizeof *s);s->id=d->id;s->name=d->name;s->stack=d->stack;s->stack_bytes=d->stack_bytes;s->min_free_bytes=d->stack_bytes-4;s->active=true;return true;}
static int find_task(const profiler_t *p,uint32_t id){size_t i;for(i=0;i<p->task_count;i++)if(p->tasks[i].active&&p->tasks[i].id==id)return (int)i;return -1;}
static void uart_push(prof_uart_ring_t *q,uint8_t b){uint16_t next=(uint16_t)((q->head+1u)%PROF_UART_CAPACITY);if(next==q->tail){q->dropped++;return;}q->bytes[q->head]=b;q->head=next;}
bool prof_uart_pop(profiler_t *p,uint8_t *out){prof_uart_ring_t *q;if(!p||!out)return false;q=&p->uart;if(q->tail==q->head)return false;*out=q->bytes[q->tail];q->tail=(uint16_t)((q->tail+1u)%PROF_UART_CAPACITY);return true;}
void prof_switch_out(profiler_t *p){uint32_t now,delta;prof_task_stats_t *s;if(!p||p->current<0||!p->read_cycles)return;s=&p->tasks[p->current];now=p->read_cycles(p->clock_context);delta=(uint32_t)(now-p->slice_start);s->total_cycles+=delta;s->last_cycles=delta;if(delta>s->max_slice_cycles)s->max_slice_cycles=delta;p->current=-1;}
void prof_switch_in(profiler_t *p,uint32_t id){int idx;if(!p||!p->read_cycles)return;if(p->current>=0)prof_switch_out(p);idx=find_task(p,id);if(idx<0)return;p->current=idx;p->slice_start=p->read_cycles(p->clock_context);}
void prof_sample_stack(profiler_t *p,uint32_t id){int idx;size_t n=4;if(!p||(idx=find_task(p,id))<0)return;prof_task_stats_t *s=&p->tasks[idx];while(n<s->stack_bytes&&s->stack[n]==PROF_STACK_FILL)n++;s->min_free_bytes=n-4;s->overflow=false;for(size_t k=0;k<4;k++)if(s->stack[k]!=PROF_STACK_GUARD)s->overflow=true;}

size_t prof_emit_report(profiler_t *p){char line[160];size_t i,total=0;int len;if(!p)return 0;len=snprintf(line,sizeof line,"task,id,total_cycles,last_cycles,max_slice_cycles,min_stack_free,overflow\r\n");for(int j=0;j<len;j++)uart_push(&p->uart,(uint8_t)line[j]);total+=(size_t)len;for(i=0;i<p->task_count;i++){prof_task_stats_t *s=&p->tasks[i];len=snprintf(line,sizeof line,"%s,%lu,%llu,%lu,%lu,%lu,%u\r\n",s->name,(unsigned long)s->id,(unsigned long long)s->total_cycles,(unsigned long)s->last_cycles,(unsigned long)s->max_slice_cycles,(unsigned long)s->min_free_bytes,s->overflow?1u:0u);if(len<0)continue;for(int j=0;j<len;j++)uart_push(&p->uart,(uint8_t)line[j]);total+=(size_t)len;}return total;}
