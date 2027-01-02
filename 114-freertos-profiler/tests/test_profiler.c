static unsigned running_task;
#define PROFILER_INSTANCE prof
#define PROF_CURRENT_TASK_ID() running_task
#include "profiler.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

static profiler_t prof;
static uint32_t cycles;
static uint8_t stacks[10][256];
static char text[PROF_UART_CAPACITY + 1];
static int locked, locks;

static uint32_t read_cycles(void *context) { CHECK(context == &cycles); return cycles; }
static void lock(void) { CHECK(!locked); locked = 1; locks++; }
static void unlock(void) { CHECK(locked); locked = 0; }

static bool add(unsigned i, const char *name) {
  return prof_register_task(&prof, &(prof_task_desc_t){i, name, stacks[i], sizeof stacks[i]});
}

static void start(void) {
  for (unsigned i = 0; i < 10; i++) prof_stack_prepare(stacks[i], sizeof stacks[i]);
  prof_init(&prof, read_cycles, &cycles);
}

static size_t drain(void) {
  size_t n = 0;
  uint8_t b;
  while (prof_uart_pop(&prof, &b)) text[n++] = (char)b;
  text[n] = '\0';
  return n;
}

static void time_is_shared_out(void) {
  cycles = 0xFFFFFF00u;
  start();
  CHECK(add(1, "a") && add(2, "b"));
  cycles += 5; running_task = 1; traceTASK_SWITCHED_IN();
  cycles += 400; traceTASK_SWITCHED_OUT(); /* the counter wraps here */
  cycles += 7; running_task = 2; traceTASK_SWITCHED_IN();
  cycles += 50; traceTASK_SWITCHED_OUT(); running_task = 9; traceTASK_SWITCHED_IN();
  cycles += 30; traceTASK_SWITCHED_OUT(); running_task = 1; traceTASK_SWITCHED_IN();
  cycles += 100; prof_switch_in(&prof, 2); /* a missing switch-out is made up for */
  cycles += 8;
  CHECK(prof.tasks[0].total_cycles == 500 && prof.tasks[0].last_cycles == 100 && prof.tasks[0].max_slice_cycles == 400);
  CHECK(prof_emit_report(&prof) == drain());
  CHECK(!strcmp(text, "task,id,total_cycles,share_percent,last_cycles,max_slice_cycles,min_stack_free,overflow\r\n"
                      "a,1,500,83.3,100,400,240,0\r\nb,2,58,9.6,50,50,240,0\r\n"
                      "(unregistered),,30,5.0,,,,\r\n(switching),,12,2.0,,,,\r\n"));
  cycles += 2; prof_switch_out(&prof);
  CHECK(prof.tasks[1].last_cycles == 10 && prof.tasks[1].total_cycles == 60);
}

static void a_task_that_never_yields_is_seen(void) {
  cycles = 3;
  start();
  CHECK(add(1, "hog"));
  prof_switch_in(&prof, 1);
  for (int i = 0; i < 5; i++) { cycles += 3000000000u; prof_update(&prof); } /* more than the counter can hold */
  prof_emit_report(&prof);
  drain();
  CHECK(strstr(text, "hog,1,15000000000,100.0,0,15000000000,240,0\r\n"));
  prof_switch_out(&prof);
  CHECK(prof.tasks[0].last_cycles == 15000000000u);
  prof_switch_in(&prof, 1);
  cycles += 4;
  prof_switch_out(&prof);
  CHECK(prof.tasks[0].last_cycles == 4 && prof.tasks[0].max_slice_cycles == 15000000000u);
}

static void stacks_are_measured(void) {
  start();
  /* FreeRTOS fills the whole stack again when it creates the task, then stores the first registers at the top. */
  memset(stacks[1], 0xA5, sizeof stacks[1]);
  memset(stacks[1] + 192, 0, 64);
  CHECK(add(1, "a") && prof_sample_stack(&prof, 1));
  CHECK(prof.tasks[0].min_free_bytes == 176 && !prof.tasks[0].overflow);
  stacks[1][40] = 0;
  CHECK(prof_sample_stack(&prof, 1) && prof.tasks[0].min_free_bytes == 24 && !prof.tasks[0].overflow);
  stacks[1][16] = 0;
  CHECK(prof_sample_stack(&prof, 1) && prof.tasks[0].min_free_bytes == 0 && !prof.tasks[0].overflow);
  memset(stacks[1] + 16, 0xA5, 240); /* the lowest value is kept */
  CHECK(prof_sample_stack(&prof, 1) && prof.tasks[0].min_free_bytes == 0);
  for (unsigned i = 0; i < PROF_STACK_GUARD_BYTES; i++) {
    start();
    CHECK(add(2, "b"));
    stacks[2][i] = 0;
    prof_emit_report(&prof);
    drain();
    CHECK(strstr(text, "b,2,0,0.0,0,0,0,1\r\n"));
    stacks[2][i] = 0xA5;
    CHECK(prof_sample_stack(&prof, 2) && prof.tasks[0].overflow); /* the alarm stays */
  }
  CHECK(!prof_sample_stack(&prof, 77));
}

static void registration(void) {
  start();
  CHECK(add(1, "a") && !add(1, "again") && !add(2, NULL));
  stacks[3][15] = 0;
  CHECK(!add(3, "not filled"));
  CHECK(!prof_register_task(&prof, &(prof_task_desc_t){4, "small", stacks[4], 16}));
  CHECK(!prof_register_task(&prof, &(prof_task_desc_t){4, "none", NULL, 64}));
  stacks[3][15] = 0xA5;
  for (unsigned i = 2; i <= 8; i++) CHECK(add(i, "x"));
  CHECK(!add(9, "ninth"));
  prof_switch_in(&prof, 5);
  cycles += 10;
  prof_update(&prof);
  CHECK(prof_remove_task(&prof, 5) && !prof_remove_task(&prof, 5) && !prof_sample_stack(&prof, 5));
  cycles += 20;
  prof_emit_report(&prof);
  drain();
  CHECK(!strstr(text, "x,5,") && strstr(text, "(unregistered),,30,100.0"));
  CHECK(add(9, "ninth") && prof.tasks[4].id == 9 && prof.tasks[4].total_cycles == 0);
}

static void reports_stay_readable(void) {
  static char longest[400];
  size_t queued = 0, sent = 0;
  start();
  memset(longest, 'n', sizeof longest - 1);
  CHECK(add(1, longest) && add(2, "x,\"y\n"));
  prof_emit_report(&prof);
  drain();
  CHECK(strstr(text, "\nnnnnnnnnnnnnnnnnnnnnnnnnnnnnnnn,1,") && strstr(text, "\r\nx__y_,2,"));
  CHECK(prof.uart.dropped == 0);
  for (int i = 0; i < 20; i++) { queued += prof_emit_report(&prof); sent += strlen(text); }
  size_t got = drain();
  CHECK(got == queued && got > PROF_UART_CAPACITY - 120 && got < PROF_UART_CAPACITY);
  CHECK(prof.uart.dropped == sent - queued);
  CHECK(text[got - 1] == '\n'); /* no line is cut off */
  for (const char *s = text; *s; s = strchr(s, '\n') + 1) {
    int commas = 0;
    for (const char *c = s; *c != '\n'; c++) commas += *c == ',';
    CHECK(commas == 7);
  }
  prof_emit_report(&prof);
  CHECK(drain() > 100); /* works again after it was full, and across the end of the ring */
}

static void lock_is_used_in_pairs(void) {
  start();
  prof_set_lock(&prof, lock, NULL);
  CHECK(!prof.lock);
  prof_set_lock(&prof, lock, unlock);
  locks = 0;
  CHECK(add(1, "a") && locks == 1);
  prof_update(&prof);
  CHECK(locks == 2);
  prof_emit_report(&prof);
  CHECK(locks == 5 && !locked);
  CHECK(prof_remove_task(&prof, 1) && locks == 6 && !locked);
  prof_switch_in(&prof, 1); prof_switch_out(&prof);
  CHECK(locks == 6); /* FreeRTOS calls the hooks with interrupts already masked */
}

static void very_large_totals(void) {
  start();
  CHECK(add(1, "a"));
  prof.elapsed_cycles = UINT64_MAX - 10;
  prof.tasks[0].total_cycles = UINT64_MAX / 2;
  prof_emit_report(&prof);
  drain();
  CHECK(strstr(text, "a,1,9223372036854775807,49.9,") || strstr(text, "a,1,9223372036854775807,50.0,"));
}

int main(void) {
  time_is_shared_out();
  a_task_that_never_yields_is_seen();
  stacks_are_measured();
  registration();
  reports_stay_readable();
  lock_is_used_in_pairs();
  very_large_totals();
  prof_init(NULL, NULL, NULL); prof_switch_in(NULL, 1); prof_switch_out(NULL); prof_update(NULL);
  prof_init(&prof, NULL, NULL); prof_switch_in(&prof, 1); prof_update(&prof);
  puts("PASS: cycle accounting, stack use, overflow alarm, report queue");
  return 0;
}
