#ifndef PROFILER_H
#define PROFILER_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define PROF_MAX_TASKS 8u
#define PROF_UART_CAPACITY 2048u
#define PROF_NAME_CHARS 31         /* longer names are cut in the report */
#define PROF_STACK_FILL 0xA5u      /* the value FreeRTOS itself fills new stacks with */
#define PROF_STACK_GUARD_BYTES 16u /* once one of the last bytes is used, the stack counts as overflowing */

typedef uint32_t (*prof_cycle_reader_t)(void *context);
typedef void (*prof_lock_t)(void);

typedef struct {
  uint32_t id;
  const char *name;
  const uint8_t *stack; /* lowest address; the stack must grow down towards it */
  size_t stack_bytes;
} prof_task_desc_t;

typedef struct {
  uint32_t id;
  const char *name;
  const uint8_t *stack;
  size_t stack_bytes;
  uint64_t total_cycles, slice_cycles, last_cycles, max_slice_cycles;
  size_t min_free_bytes; /* never touched, not counting the guard */
  bool overflow;         /* stays set */
  bool active;
} prof_task_stats_t;

typedef struct {
  volatile uint8_t bytes[PROF_UART_CAPACITY];
  volatile uint16_t head, tail;
  uint32_t dropped; /* bytes of report lines that did not fit */
} prof_uart_ring_t;

typedef struct {
  prof_task_stats_t tasks[PROF_MAX_TASKS];
  int current; /* index, or one of the two below */
  uint32_t last_read;
  uint64_t elapsed_cycles, unregistered_cycles, switching_cycles;
  prof_cycle_reader_t read_cycles;
  void *clock_context;
  prof_lock_t lock, unlock;
  prof_uart_ring_t uart;
} profiler_t;

#define PROF_SWITCHING (-1)    /* between two tasks, or before the first */
#define PROF_UNREGISTERED (-2) /* a task that was never registered */

void prof_init(profiler_t *p, prof_cycle_reader_t reader, void *clock_context);
/* Optional. Called around every access that a task switch must not interrupt. */
void prof_set_lock(profiler_t *p, prof_lock_t lock, prof_lock_t unlock);
/* Only needed before creating a task if FreeRTOS does not fill stacks itself. */
void prof_stack_prepare(uint8_t *stack, size_t bytes);
/* False for a stack that is not filled at its low end, because its use cannot be measured. */
bool prof_register_task(profiler_t *p, const prof_task_desc_t *desc);
/* Call before a task's stack is freed. */
bool prof_remove_task(profiler_t *p, uint32_t task_id);
void prof_switch_in(profiler_t *p, uint32_t task_id);
void prof_switch_out(profiler_t *p);
/* Adds up the time so far. Call at least once per turn of the 32-bit counter if tasks can run that long. */
void prof_update(profiler_t *p);
bool prof_sample_stack(profiler_t *p, uint32_t task_id);
bool prof_uart_pop(profiler_t *p, uint8_t *byte_out);
/* Samples all stacks and queues a CSV report, including the task that is running now. Returns the bytes queued. */
size_t prof_emit_report(profiler_t *p);

/* FreeRTOS hooks: define PROFILER_INSTANCE and PROF_CURRENT_TASK_ID() before
 * including this file from FreeRTOSConfig.h. */
#ifdef PROFILER_INSTANCE
#define traceTASK_SWITCHED_OUT() prof_switch_out(&(PROFILER_INSTANCE))
#define traceTASK_SWITCHED_IN() prof_switch_in(&(PROFILER_INSTANCE), (uint32_t)PROF_CURRENT_TASK_ID())
#endif
#endif
