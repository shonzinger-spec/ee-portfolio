#ifndef PROFILER_H
#define PROFILER_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define PROF_MAX_TASKS 8u
#define PROF_UART_CAPACITY 1024u
#define PROF_STACK_FILL 0xA5u
#define PROF_STACK_GUARD 0xD3u

typedef uint32_t (*prof_cycle_reader_t)(void *context);
typedef struct { uint32_t id; const char *name; uint8_t *stack; size_t stack_bytes; } prof_task_desc_t;
typedef struct { uint32_t id; const char *name; uint8_t *stack; size_t stack_bytes; uint64_t total_cycles; uint32_t last_cycles,max_slice_cycles; size_t min_free_bytes; bool overflow; bool active; } prof_task_stats_t;
typedef struct { uint8_t bytes[PROF_UART_CAPACITY]; volatile uint16_t head,tail; uint32_t dropped; } prof_uart_ring_t;
typedef struct { prof_task_stats_t tasks[PROF_MAX_TASKS]; size_t task_count; int current; uint32_t slice_start; prof_cycle_reader_t read_cycles; void *clock_context; prof_uart_ring_t uart; } profiler_t;
void prof_init(profiler_t *p,prof_cycle_reader_t reader,void *clock_context);
bool prof_register_task(profiler_t *p,const prof_task_desc_t *desc);
void prof_switch_in(profiler_t *p,uint32_t task_id);
void prof_switch_out(profiler_t *p);
void prof_sample_stack(profiler_t *p,uint32_t task_id);
bool prof_uart_pop(profiler_t *p,uint8_t *byte_out);
size_t prof_emit_report(profiler_t *p);
void prof_stack_prepare(uint8_t *stack,size_t bytes);

/* FreeRTOS port glue: define PROFILER_INSTANCE, PROF_CURRENT_TASK_ID(), and
 * PROF_READ_CYCLES(context) before including in FreeRTOSConfig.h / port glue. */
#ifdef PROFILER_INSTANCE
#define traceTASK_SWITCHED_OUT() prof_switch_out(&(PROFILER_INSTANCE))
#define traceTASK_SWITCHED_IN() prof_switch_in(&(PROFILER_INSTANCE),(uint32_t)PROF_CURRENT_TASK_ID())
#endif
#endif
