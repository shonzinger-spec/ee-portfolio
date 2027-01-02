#include "ftl.h"
#include <string.h>

#define FTL_MAGIC 0x46544C32u

uint32_t ftl_crc32(const void *data, size_t length) {
  const uint8_t *bytes = data;
  uint32_t crc = 0xFFFFFFFFu;
  for (size_t i = 0; i < length; i++) {
    crc ^= bytes[i];
    for (unsigned k = 0; k < 8; k++) crc = (crc >> 1) ^ ((crc & 1u) ? 0xEDB88320u : 0u);
  }
  return crc ^ 0xFFFFFFFFu;
}

/* ---- chip ---- */

void flash_factory_new(flash_t *flash) {
  memset(flash, 0, sizeof *flash);
  memset(flash->data, FTL_ERASED_BYTE, sizeof flash->data);
  memset(flash->header, FTL_ERASED_BYTE, sizeof flash->header);
  memset(flash->log, FTL_ERASED_BYTE, sizeof flash->log);
}

void flash_power_on(flash_t *flash) {
  flash->dead = false;
  flash->fail_at_operation = 0;
}

/* Returns how much of the operation still happens: all of it, or half when the supply fails now. */
static size_t allowed(flash_t *flash, size_t length) {
  if (flash->dead) return 0;
  if (++flash->operations == flash->fail_at_operation) {
    flash->dead = true;
    return length / 2;
  }
  return length;
}

bool flash_program(flash_t *flash, void *where, const void *what, size_t length) {
  uint8_t *to = where;
  const uint8_t *from = what;
  size_t n = allowed(flash, length);
  for (size_t i = 0; i < n; i++) to[i] &= from[i];
  return !flash->dead;
}

static bool erase(flash_t *flash, void *where, size_t length, unsigned counter) {
  size_t n = allowed(flash, length);
  memset(where, FTL_ERASED_BYTE, n);
  if (n) flash->true_erases[counter]++;
  return !flash->dead;
}

static bool blank(const void *where, size_t length) {
  const uint8_t *bytes = where;
  for (size_t i = 0; i < length; i++)
    if (bytes[i] != FTL_ERASED_BYTE) return false;
  return true;
}

/* ---- log ---- */

static uint32_t record_crc(const ftl_record_t *r) { return ftl_crc32(r, offsetof(ftl_record_t, crc)); }
static uint32_t header_crc(const ftl_header_t *h) { return ftl_crc32(h, offsetof(ftl_header_t, crc)); }

static bool header_valid(const ftl_header_t *h) { return h->magic == FTL_MAGIC && h->crc == header_crc(h); }

static bool record_valid(const ftl_record_t *r) {
  return r->crc == record_crc(r) && r->physical_block < FTL_PHYSICAL_BLOCKS &&
         (r->logical_block < FTL_LOGICAL_BLOCKS || r->logical_block == FTL_NONE);
}

static bool put_record(ftl_t *f, unsigned area, unsigned slot, uint16_t logical, uint16_t physical, uint32_t data_crc) {
  ftl_record_t r, *where = &f->flash->log[area][slot];
  memset(&r, 0, sizeof r);
  r.sequence = f->next_sequence;
  r.logical_block = logical;
  r.physical_block = physical;
  r.erase_count = f->erase_count[physical];
  r.data_crc = data_crc;
  r.crc = record_crc(&r);
  if (!flash_program(f->flash, where, &r, offsetof(ftl_record_t, crc))) return false;
  if (!flash_program(f->flash, &where->crc, &r.crc, sizeof r.crc)) return false;
  f->next_sequence++;
  return true;
}

/* Copy what is still needed into the other log area. The old area stays valid until the new header is complete. */
static ftl_status_t renew_log(ftl_t *f) {
  unsigned area = (f->log_area + 1u) % FTL_LOG_AREAS, slot = 0;
  flash_t *flash = f->flash;
  ftl_header_t h;
  /* Header first: once it is gone, a half-erased area cannot be mistaken for a good one. */
  if (!erase(flash, &flash->header[area], sizeof flash->header[area], FTL_PHYSICAL_BLOCKS + area)) return FTL_POWER_CUT;
  if (!erase(flash, flash->log[area], sizeof flash->log[area], FTL_PHYSICAL_BLOCKS + area)) return FTL_POWER_CUT;
  for (uint16_t p = 0; p < FTL_PHYSICAL_BLOCKS; p++) {
    uint16_t logical = FTL_NONE;
    for (uint16_t b = 0; b < FTL_LOGICAL_BLOCKS; b++)
      if (f->mapping[b] == (int)p) logical = b;
    if (!put_record(f, area, slot++, logical, p, logical == FTL_NONE ? 0 : f->data_crc[logical])) return FTL_POWER_CUT;
  }
  h.magic = FTL_MAGIC;
  h.generation = f->generation + 1;
  h.erase_count = f->log_erases[area] + 1;
  h.crc = header_crc(&h);
  if (!flash_program(flash, &flash->header[area], &h, offsetof(ftl_header_t, crc))) return FTL_POWER_CUT;
  if (!flash_program(flash, &flash->header[area].crc, &h.crc, sizeof h.crc)) return FTL_POWER_CUT;
  f->generation = h.generation;
  f->log_erases[area] = h.erase_count;
  f->log_area = (uint8_t)area;
  f->log_used = (uint16_t)slot;
  return FTL_OK;
}

static void forget(ftl_t *f, flash_t *flash) {
  memset(f, 0, sizeof *f);
  f->flash = flash;
  for (unsigned b = 0; b < FTL_LOGICAL_BLOCKS; b++) f->mapping[b] = -1;
  f->next_sequence = 1;
}

ftl_status_t ftl_format(ftl_t *f, flash_t *flash) {
  if (!f || !flash) return FTL_BAD_ARGUMENT;
  forget(f, flash);
  /* An old header must not win over the new one. */
  for (unsigned a = 0; a < FTL_LOG_AREAS; a++)
    if (!blank(&flash->header[a], sizeof flash->header[a]) &&
        !erase(flash, &flash->header[a], sizeof flash->header[a], FTL_PHYSICAL_BLOCKS + a))
      return FTL_POWER_CUT;
  return renew_log(f);
}

ftl_status_t ftl_mount(ftl_t *f, flash_t *flash) {
  int area = -1;
  bool gap = false;
  uint32_t last = 0;
  if (!f || !flash) return FTL_BAD_ARGUMENT;
  forget(f, flash);
  for (unsigned a = 0; a < FTL_LOG_AREAS; a++) {
    const ftl_header_t *h = &flash->header[a];
    if (!header_valid(h)) continue;
    f->log_erases[a] = h->erase_count;
    if (area < 0 || h->generation > f->generation) {
      area = (int)a;
      f->generation = h->generation;
    }
  }
  if (area < 0) return FTL_NOT_FORMATTED;
  f->log_area = (uint8_t)area;
  for (uint16_t i = 0; i < FTL_LOG_RECORDS; i++) {
    const ftl_record_t *r = &flash->log[area][i];
    if (blank(r, sizeof *r)) continue;
    /* A half-written entry cannot be written again without an erase, so its place is used up. */
    f->log_used = (uint16_t)(i + 1u);
    if (!record_valid(r)) continue;
    /* A power cut reuses the number of the lost entry. A missing number means a good entry was damaged later. */
    if (last && r->sequence != last + 1) gap = true;
    if (!last && i) gap = true;
    last = r->sequence;
    f->erase_count[r->physical_block] = r->erase_count;
    if (r->logical_block != FTL_NONE) {
      f->mapping[r->logical_block] = (int16_t)r->physical_block;
      f->data_crc[r->logical_block] = r->data_crc;
    }
  }
  f->next_sequence = last + 1;
  return gap ? FTL_LOG_DAMAGED : FTL_OK;
}

/* ---- blocks ---- */

static bool mapped(const ftl_t *f, unsigned physical) {
  for (unsigned b = 0; b < FTL_LOGICAL_BLOCKS; b++)
    if (f->mapping[b] == (int)physical) return true;
  return false;
}

static bool intact(const ftl_t *f, unsigned logical) {
  const uint8_t *block = &f->flash->data[f->mapping[logical]][0][0];
  return ftl_crc32(block, sizeof f->flash->data[0]) == f->data_crc[logical];
}

/* Write a whole block somewhere new, then record it. Until the record counts, the old copy is the valid one. */
static ftl_status_t place(ftl_t *f, uint16_t logical, unsigned physical,
                          uint8_t content[FTL_PAGES_PER_BLOCK][FTL_PAGE_BYTES]) {
  flash_t *flash = f->flash;
  uint32_t crc = ftl_crc32(content, sizeof flash->data[0]);
  if (f->log_used >= FTL_LOG_RECORDS) {
    ftl_status_t s = renew_log(f);
    if (s != FTL_OK) return s;
  }
  if (!erase(flash, flash->data[physical], sizeof flash->data[physical], physical)) return FTL_POWER_CUT;
  f->erase_count[physical]++;
  for (unsigned p = 0; p < FTL_PAGES_PER_BLOCK; p++)
    if (!blank(content[p], FTL_PAGE_BYTES) && !flash_program(flash, flash->data[physical][p], content[p], FTL_PAGE_BYTES))
      return FTL_POWER_CUT;
  if (ftl_crc32(flash->data[physical], sizeof flash->data[physical]) != crc) return FTL_DATA_DAMAGED;
  if (!put_record(f, f->log_area, f->log_used, logical, (uint16_t)physical, crc)) return FTL_POWER_CUT;
  f->log_used++;
  f->mapping[logical] = (int16_t)physical;
  f->data_crc[logical] = crc;
  return FTL_OK;
}

ftl_status_t ftl_read(const ftl_t *f, uint16_t logical, uint16_t page, uint8_t out[FTL_PAGE_BYTES]) {
  if (!f || !out || logical >= FTL_LOGICAL_BLOCKS || page >= FTL_PAGES_PER_BLOCK) return FTL_BAD_ARGUMENT;
  if (f->flash->dead) return FTL_POWER_CUT;
  if (f->mapping[logical] < 0) {
    memset(out, FTL_ERASED_BYTE, FTL_PAGE_BYTES);
    return FTL_OK;
  }
  if (!intact(f, logical)) return FTL_DATA_DAMAGED;
  memcpy(out, f->flash->data[f->mapping[logical]][page], FTL_PAGE_BYTES);
  return FTL_OK;
}

ftl_status_t ftl_write(ftl_t *f, uint16_t logical, uint16_t page, const uint8_t in[FTL_PAGE_BYTES]) {
  uint8_t content[FTL_PAGES_PER_BLOCK][FTL_PAGE_BYTES];
  int best = -1;
  ftl_status_t s;
  if (!f || !in || logical >= FTL_LOGICAL_BLOCKS || page >= FTL_PAGES_PER_BLOCK) return FTL_BAD_ARGUMENT;
  if (f->flash->dead) return FTL_POWER_CUT;
  memset(content, FTL_ERASED_BYTE, sizeof content);
  if (f->mapping[logical] >= 0) {
    /* Copying damaged pages would give them a fresh, valid checksum. */
    if (!intact(f, logical)) return FTL_DATA_DAMAGED;
    memcpy(content, f->flash->data[f->mapping[logical]], sizeof content);
  }
  memcpy(content[page], in, FTL_PAGE_BYTES);
  for (unsigned p = 0; p < FTL_PHYSICAL_BLOCKS; p++)
    if (!mapped(f, p) && (best < 0 || f->erase_count[p] < f->erase_count[best])) best = (int)p;
  if (best < 0) return FTL_NO_SPACE;
  s = place(f, logical, (unsigned)best, content);
  if (s != FTL_OK) return s;
  s = ftl_level_wear(f, FTL_WEAR_GAP);
  return s == FTL_POWER_CUT ? s : FTL_OK;
}

/* Data that never changes keeps its block fresh while the others wear out. Move it to the most worn free block. */
ftl_status_t ftl_level_wear(ftl_t *f, uint32_t gap) {
  int resting = -1, worn = -1;
  uint8_t content[FTL_PAGES_PER_BLOCK][FTL_PAGE_BYTES];
  if (!f) return FTL_BAD_ARGUMENT;
  if (f->flash->dead) return FTL_POWER_CUT;
  for (unsigned b = 0; b < FTL_LOGICAL_BLOCKS; b++)
    if (f->mapping[b] >= 0 &&
        (resting < 0 || f->erase_count[f->mapping[b]] < f->erase_count[f->mapping[resting]])) resting = (int)b;
  for (unsigned p = 0; p < FTL_PHYSICAL_BLOCKS; p++)
    if (!mapped(f, p) && (worn < 0 || f->erase_count[p] > f->erase_count[worn])) worn = (int)p;
  if (resting < 0 || worn < 0 || f->erase_count[worn] <= f->erase_count[f->mapping[resting]] + gap) return FTL_NOTHING_TO_DO;
  if (!intact(f, (unsigned)resting)) return FTL_DATA_DAMAGED;
  memcpy(content, f->flash->data[f->mapping[resting]], sizeof content);
  return place(f, (uint16_t)resting, (unsigned)worn, content);
}
