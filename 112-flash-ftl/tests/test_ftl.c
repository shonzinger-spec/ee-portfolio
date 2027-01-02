#include "ftl.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)

typedef uint8_t page_t[FTL_PAGE_BYTES];
typedef struct { page_t page[FTL_LOGICAL_BLOCKS][FTL_PAGES_PER_BLOCK]; } model_t;

static flash_t flash;
static ftl_t ftl;
static uint32_t seed;
static uint32_t rnd(uint32_t n) { seed = seed * 1664525u + 1013904223u; return (seed >> 8) % n; }

static void start(void) { flash_factory_new(&flash); CHECK(ftl_format(&ftl, &flash) == FTL_OK); }
/* A power cut loses all working memory; fill it with rubbish to be sure. */
static ftl_status_t restart(void) { memset(&ftl, 0xA7, sizeof ftl); flash_power_on(&flash); return ftl_mount(&ftl, &flash); }
static ftl_status_t put(unsigned block, unsigned page, int value) { page_t p; memset(p, value, sizeof p); return ftl_write(&ftl, (uint16_t)block, (uint16_t)page, p); }
static int get(unsigned block, unsigned page) {
  page_t p;
  ftl_status_t s = ftl_read(&ftl, (uint16_t)block, (uint16_t)page, p);
  if (s != FTL_OK) return (int)s;
  for (unsigned i = 1; i < sizeof p; i++) CHECK(p[i] == p[0]);
  return p[0];
}

static void chip_rules(void) {
  const uint8_t a[4] = {0xF0, 0xF0, 0xF0, 0xF0}, b[4] = {0x3C, 0x3C, 0x3C, 0x3C};
  uint8_t *where = flash.data[2][1];
  flash_factory_new(&flash);
  CHECK(flash_program(&flash, where, a, 4) && flash_program(&flash, where, b, 4));
  CHECK(where[0] == 0x30 && where[3] == 0x30 && where[4] == 0xFF); /* bits are only ever cleared */
  flash.fail_at_operation = 3;
  CHECK(!flash_program(&flash, where + 8, a, 4) && where[9] == 0xF0 && where[10] == 0xFF); /* half done */
  CHECK(!flash_program(&flash, where + 12, a, 4) && where[12] == 0xFF); /* nothing after that */
  flash_power_on(&flash);
  CHECK(flash_program(&flash, where + 12, a, 4) && where[12] == 0xF0);
}

static void basics(void) {
  page_t p = {0};
  CHECK(ftl_crc32("123456789", 9) == 0xCBF43926u);
  flash_factory_new(&flash);
  CHECK(ftl_mount(&ftl, &flash) == FTL_NOT_FORMATTED);
  start();
  CHECK(get(2, 3) == 0xFF);
  CHECK(put(0, 0, 0x11) == FTL_OK && put(0, 5, 0x22) == FTL_OK && put(3, 7, 0x33) == FTL_OK && put(0, 0, 0x44) == FTL_OK);
  for (int again = 0; again < 2; again++) {
    CHECK(get(0, 0) == 0x44 && get(0, 5) == 0x22 && get(0, 1) == 0xFF && get(3, 7) == 0x33 && get(1, 0) == 0xFF);
    CHECK(restart() == FTL_OK);
  }
  CHECK(ftl_read(&ftl, FTL_LOGICAL_BLOCKS, 0, p) == FTL_BAD_ARGUMENT && ftl_read(&ftl, 0, FTL_PAGES_PER_BLOCK, p) == FTL_BAD_ARGUMENT);
  CHECK(ftl_write(&ftl, FTL_LOGICAL_BLOCKS, 0, p) == FTL_BAD_ARGUMENT && ftl_write(&ftl, 0, FTL_PAGES_PER_BLOCK, p) == FTL_BAD_ARGUMENT);
  CHECK(ftl_read(&ftl, 0, 0, NULL) == FTL_BAD_ARGUMENT && ftl_write(&ftl, 0, 0, NULL) == FTL_BAD_ARGUMENT && ftl_mount(NULL, &flash) == FTL_BAD_ARGUMENT);
  CHECK(ftl_format(&ftl, &flash) == FTL_OK && get(0, 0) == 0xFF && restart() == FTL_OK && get(0, 0) == 0xFF);
}

/* Cut the power during every single chip operation of a busy period, and again during what follows the restart. */
static void every_power_cut(void) {
  enum { STEPS = 130 };
  unsigned cuts = 0, kept_old = 0, kept_new = 0;
  uint32_t total;
  for (uint32_t cut = 0;; cut++) {
    model_t m;
    memset(&m, 0xFF, sizeof m);
    start();
    seed = 7;
    flash.operations = 0;
    flash.fail_at_operation = cut;
    for (unsigned i = 0; i < STEPS; i++) {
      unsigned b = i == 0 ? 3 : rnd(10) < 9 ? 0 : rnd(3), /* block 3 is written once and then rests */
               g = rnd(FTL_PAGES_PER_BLOCK);
      page_t next, seen;
      for (unsigned k = 0; k < sizeof next; k++) next[k] = (uint8_t)rnd(256);
      ftl_status_t s = ftl_write(&ftl, (uint16_t)b, (uint16_t)g, next);
      if (s == FTL_POWER_CUT) {
        cuts++;
        CHECK(ftl_write(&ftl, 0, 0, next) == FTL_POWER_CUT && ftl_read(&ftl, 0, 0, seen) == FTL_POWER_CUT);
        CHECK(restart() == FTL_OK);
        CHECK(ftl_read(&ftl, (uint16_t)b, (uint16_t)g, seen) == FTL_OK);
        bool is_new = !memcmp(seen, next, sizeof next), is_old = !memcmp(seen, m.page[b][g], sizeof next);
        CHECK(is_new || is_old); /* all of the new page or all of the old one */
        if (is_new) { memcpy(m.page[b][g], next, sizeof next); kept_new++; } else kept_old++;
        flash.operations = 0;
        flash.fail_at_operation = 1 + cut % 23; /* a second cut soon after the first */
        if (cuts % 2) flash.fail_at_operation = 0;
      } else {
        CHECK(s == FTL_OK);
        memcpy(m.page[b][g], next, sizeof next);
      }
      if (s == FTL_POWER_CUT || i + 1 == STEPS || i % 16 == 0)
        for (unsigned x = 0; x < FTL_LOGICAL_BLOCKS; x++) for (unsigned y = 0; y < FTL_PAGES_PER_BLOCK; y++)
          CHECK(ftl_read(&ftl, (uint16_t)x, (uint16_t)y, seen) == FTL_OK && !memcmp(seen, m.page[x][y], sizeof seen));
    }
    if (!cut) { total = flash.operations; CHECK(total > 1000); CHECK(ftl.generation >= 3); }
    else if (cut > total) break;
  }
  CHECK(kept_old > 2000 && kept_new > 5);
  printf("power cut at each of %u chip operations: %u cuts, %u kept the old page, %u the new one\n", (unsigned)total, cuts, kept_old, kept_new);
}

static void format_survives_power_cuts(void) {
  for (uint32_t cut = 1;; cut++) {
    start();
    CHECK(put(1, 1, 0x55) == FTL_OK);
    flash.operations = 0;
    flash.fail_at_operation = cut;
    ftl_status_t s = ftl_format(&ftl, &flash);
    if (s == FTL_OK) { CHECK(cut > 10); break; }
    CHECK(s == FTL_POWER_CUT);
    s = restart();
    CHECK(s == FTL_NOT_FORMATTED || (s == FTL_OK && (get(1, 1) == 0x55 || get(1, 1) == 0xFF)));
  }
}

static void long_life_and_even_wear(void) {
  unsigned low = ~0u, high = 0, restarts = 0;
  start();
  for (unsigned b = 0; b < FTL_LOGICAL_BLOCKS; b++) CHECK(put(b, 0, 0x10 + (int)b) == FTL_OK);
  for (unsigned i = 0; i < 20000; i++) {
    CHECK(put(0, 1 + i % 7, (int)(i % 251)) == FTL_OK);
    if (i % 997 == 0) { CHECK(restart() == FTL_OK); restarts++; }
  }
  for (unsigned b = 0; b < FTL_LOGICAL_BLOCKS; b++) CHECK(get(b, 0) == 0x10 + (int)b);
  for (unsigned p = 0; p < FTL_PHYSICAL_BLOCKS; p++) {
    CHECK(ftl.erase_count[p] == flash.true_erases[p]); /* wear counts survive restarts */
    if (flash.true_erases[p] < low) low = flash.true_erases[p];
    if (flash.true_erases[p] > high) high = flash.true_erases[p];
  }
  CHECK(high - low <= FTL_WEAR_GAP + 2 && low > 2000);
  CHECK(2 * ftl.log_erases[0] == flash.true_erases[FTL_PHYSICAL_BLOCKS]); /* header and log are erased separately */
  printf("20000 writes to one block: %u to %u erases per block, %u restarts\n", low, high, restarts);
}

static void wear_rules(void) {
  start();
  CHECK(put(0, 0, 1) == FTL_OK && put(1, 0, 2) == FTL_OK);
  CHECK(ftl_level_wear(&ftl, 8) == FTL_NOTHING_TO_DO);
  ftl.erase_count[5] = 9;
  CHECK(ftl_level_wear(&ftl, 8) == FTL_NOTHING_TO_DO);
  ftl.erase_count[5] = 10; ftl.erase_count[6] = 7;
  ftl.erase_count[ftl.mapping[0]] = 3;
  CHECK(ftl_level_wear(&ftl, 8) == FTL_OK);
  CHECK(ftl.mapping[1] == 5 && ftl.erase_count[5] == 11 && get(0, 0) == 1 && get(1, 0) == 2);
  for (unsigned p = 0; p < FTL_PHYSICAL_BLOCKS; p++) ftl.erase_count[p] = 20;
  ftl.erase_count[6] = 19;
  CHECK(put(2, 0, 3) == FTL_OK && ftl.mapping[2] == 6);
}

static unsigned last_record_of(unsigned block) {
  unsigned found = 0;
  for (unsigned i = 0; i < ftl.log_used; i++) if (flash.log[ftl.log_area][i].logical_block == block) found = i;
  return found;
}

static void damage_is_reported(void) {
  page_t p;
  start();
  CHECK(put(0, 0, 0x11) == FTL_OK);
  flash.data[ftl.mapping[0]][4][9] ^= 0x40;
  CHECK(ftl_read(&ftl, 0, 0, p) == FTL_DATA_DAMAGED && put(0, 1, 0x22) == FTL_DATA_DAMAGED);
  CHECK(put(1, 0, 0x33) == FTL_OK && get(1, 0) == 0x33);
  ftl.erase_count[7] = 50;
  CHECK(put(2, 0, 0x44) == FTL_OK && ftl_level_wear(&ftl, 8) == FTL_DATA_DAMAGED);
  /* The newest entry of a block is damaged long after it was written, and its older space has been reused. */
  start();
  CHECK(put(0, 0, 0x11) == FTL_OK && put(0, 0, 0x22) == FTL_OK);
  for (int i = 0; i < 20; i++) CHECK(put(1, 0, 0x77) == FTL_OK);
  flash.log[ftl.log_area][last_record_of(0)].physical_block ^= 1;
  CHECK(restart() == FTL_LOG_DAMAGED);
  CHECK(ftl_read(&ftl, 0, 0, p) == FTL_DATA_DAMAGED && get(1, 0) == 0x77);
  /* The very first entry of the log is damaged. */
  start();
  CHECK(put(0, 0, 0x11) == FTL_OK);
  flash.log[ftl.log_area][0].crc ^= 1;
  CHECK(restart() == FTL_LOG_DAMAGED && get(0, 0) == 0x11);
  /* A damaged header: the previous log area takes over only if it is itself valid. */
  start();
  flash.header[ftl.log_area].generation ^= 2;
  CHECK(restart() == FTL_NOT_FORMATTED);
}

int main(void) {
  chip_rules();
  basics();
  every_power_cut();
  format_survives_power_cuts();
  long_life_and_even_wear();
  wear_rules();
  damage_is_reported();
  puts("PASS: flash translation layer");
  return 0;
}
