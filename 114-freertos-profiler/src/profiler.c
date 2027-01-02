#include "profiler.h"
#include <stdio.h>
#include <string.h>

void prof_init(profiler_t *p, prof_cycle_reader_t reader, void *context) {
  if (!p) return;
  memset(p, 0, sizeof *p);
  p->current = PROF_SWITCHING;
  p->read_cycles = reader;
  p->clock_context = context;
  if (reader) p->last_read = reader(context);
}

void prof_set_lock(profiler_t *p, prof_lock_t lock, prof_lock_t unlock) {
  if (!p || !lock != !unlock) return;
  p->lock = lock;
  p->unlock = unlock;
}

static void enter(const profiler_t *p) { if (p->lock) p->lock(); }
static void leave(const profiler_t *p) { if (p->unlock) p->unlock(); }

void prof_stack_prepare(uint8_t *stack, size_t bytes) {
  if (stack) memset(stack, PROF_STACK_FILL, bytes);
}

static int find_task(const profiler_t *p, uint32_t id) {
  for (unsigned i = 0; i < PROF_MAX_TASKS; i++)
    if (p->tasks[i].active && p->tasks[i].id == id) return (int)i;
  return PROF_UNREGISTERED;
}

static bool guard_intact(const uint8_t *stack) {
  for (unsigned i = 0; i < PROF_STACK_GUARD_BYTES; i++)
    if (stack[i] != PROF_STACK_FILL) return false;
  return true;
}

static void sample(prof_task_stats_t *s) {
  size_t n = PROF_STACK_GUARD_BYTES;
  while (n < s->stack_bytes && s->stack[n] == PROF_STACK_FILL) n++;
  n -= PROF_STACK_GUARD_BYTES;
  if (!guard_intact(s->stack)) { s->overflow = true; n = 0; }
  if (n < s->min_free_bytes) s->min_free_bytes = n;
}

bool prof_register_task(profiler_t *p, const prof_task_desc_t *d) {
  if (!p || !d || !d->name || !d->stack || d->stack_bytes <= PROF_STACK_GUARD_BYTES) return false;
  if (find_task(p, d->id) >= 0 || !guard_intact(d->stack)) return false;
  for (unsigned i = 0; i < PROF_MAX_TASKS; i++) {
    prof_task_stats_t *s = &p->tasks[i];
    if (s->active) continue;
    enter(p);
    memset(s, 0, sizeof *s);
    s->id = d->id;
    s->name = d->name;
    s->stack = d->stack;
    s->stack_bytes = d->stack_bytes;
    s->min_free_bytes = d->stack_bytes - PROF_STACK_GUARD_BYTES;
    s->active = true;
    leave(p);
    return true;
  }
  return false;
}

bool prof_remove_task(profiler_t *p, uint32_t id) {
  int i;
  if (!p || (i = find_task(p, id)) < 0) return false;
  enter(p);
  p->unregistered_cycles += p->tasks[i].total_cycles; /* the totals still add up */
  p->tasks[i].active = false;
  if (p->current == i) p->current = PROF_UNREGISTERED;
  leave(p);
  return true;
}

/* Gives the time since the last reading to whatever was running. Unsigned subtraction allows one counter wrap. */
static void account(profiler_t *p) {
  uint32_t now = p->read_cycles(p->clock_context), passed = now - p->last_read;
  p->last_read = now;
  p->elapsed_cycles += passed;
  if (p->current >= 0) {
    prof_task_stats_t *s = &p->tasks[p->current];
    s->total_cycles += passed;
    s->slice_cycles += passed;
    if (s->slice_cycles > s->max_slice_cycles) s->max_slice_cycles = s->slice_cycles;
  } else if (p->current == PROF_UNREGISTERED) p->unregistered_cycles += passed;
  else p->switching_cycles += passed;
}

void prof_switch_out(profiler_t *p) {
  if (!p || !p->read_cycles) return;
  account(p);
  if (p->current >= 0) {
    p->tasks[p->current].last_cycles = p->tasks[p->current].slice_cycles;
    p->tasks[p->current].slice_cycles = 0;
  }
  p->current = PROF_SWITCHING;
}

void prof_switch_in(profiler_t *p, uint32_t id) {
  if (!p || !p->read_cycles) return;
  prof_switch_out(p);
  p->current = find_task(p, id);
}

void prof_update(profiler_t *p) {
  if (!p || !p->read_cycles) return;
  enter(p);
  account(p);
  leave(p);
}

bool prof_sample_stack(profiler_t *p, uint32_t id) {
  int i;
  if (!p || (i = find_task(p, id)) < 0) return false;
  sample(&p->tasks[i]);
  return true;
}

/* A line is queued whole or not at all. */
static size_t queue_line(prof_uart_ring_t *q, const char *line, int length) {
  unsigned used = (q->head + PROF_UART_CAPACITY - q->tail) % PROF_UART_CAPACITY;
  if (length <= 0) return 0;
  if ((unsigned)length > PROF_UART_CAPACITY - 1u - used) {
    q->dropped += (uint32_t)length;
    return 0;
  }
  for (int i = 0; i < length; i++) {
    q->bytes[q->head] = (uint8_t)line[i];
    q->head = (uint16_t)((q->head + 1u) % PROF_UART_CAPACITY);
  }
  return (size_t)length;
}

bool prof_uart_pop(profiler_t *p, uint8_t *out) {
  prof_uart_ring_t *q;
  if (!p || !out) return false;
  q = &p->uart;
  if (q->tail == q->head) return false;
  *out = q->bytes[q->tail];
  q->tail = (uint16_t)((q->tail + 1u) % PROF_UART_CAPACITY);
  return true;
}

static unsigned per_mille(uint64_t part, uint64_t whole) {
  while (whole > UINT64_MAX / 1000u) { part >>= 1; whole >>= 1; }
  return whole ? (unsigned)(part * 1000u / whole) : 0u;
}

size_t prof_emit_report(profiler_t *p) {
  char line[256], name[PROF_NAME_CHARS + 1];
  size_t queued = 0;
  uint64_t elapsed, other[2];
  static const char *const other_name[2] = {"(unregistered)", "(switching)"};
  if (!p) return 0;
  prof_update(p);
  enter(p);
  elapsed = p->elapsed_cycles;
  other[0] = p->unregistered_cycles;
  other[1] = p->switching_cycles;
  leave(p);
  queued += queue_line(&p->uart, line, snprintf(line, sizeof line,
      "task,id,total_cycles,share_percent,last_cycles,max_slice_cycles,min_stack_free,overflow\r\n"));
  for (unsigned i = 0; i < PROF_MAX_TASKS; i++) {
    prof_task_stats_t s;
    unsigned share, k;
    if (!p->tasks[i].active) continue;
    sample(&p->tasks[i]);
    enter(p); /* a consistent copy, even if this task is switched out while it reports */
    s = p->tasks[i];
    leave(p);
    for (k = 0; k < PROF_NAME_CHARS && s.name[k]; k++)
      name[k] = s.name[k] == ',' || s.name[k] == '"' || (unsigned char)s.name[k] < 32 ? '_' : s.name[k];
    name[k] = '\0';
    share = per_mille(s.total_cycles, elapsed);
    queued += queue_line(&p->uart, line, snprintf(line, sizeof line, "%s,%lu,%llu,%u.%u,%llu,%llu,%lu,%u\r\n", name,
        (unsigned long)s.id, (unsigned long long)s.total_cycles, share / 10u, share % 10u, (unsigned long long)s.last_cycles,
        (unsigned long long)s.max_slice_cycles, (unsigned long)s.min_free_bytes, s.overflow ? 1u : 0u));
  }
  for (unsigned i = 0; i < 2; i++) {
    unsigned share = per_mille(other[i], elapsed);
    queued += queue_line(&p->uart, line, snprintf(line, sizeof line, "%s,,%llu,%u.%u,,,,\r\n", other_name[i],
        (unsigned long long)other[i], share / 10u, share % 10u));
  }
  return queued;
}
