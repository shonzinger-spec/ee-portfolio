#ifndef FTL_H
#define FTL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FTL_LOGICAL_BLOCKS 4
#define FTL_PHYSICAL_BLOCKS 8
#define FTL_PAGES_PER_BLOCK 8
#define FTL_PAGE_BYTES 32
#define FTL_LOG_AREAS 2
#define FTL_LOG_RECORDS 64
#define FTL_ERASED_BYTE 0xFFu
#define FTL_WEAR_GAP 8u /* move resting data once wear differs by more than this */

typedef enum {
  FTL_OK = 0,
  FTL_POWER_CUT = 1,     /* the supply failed: nothing works until ftl_mount */
  FTL_LOG_DAMAGED = 2,   /* mounted, but a log entry is missing: a block may be older than expected */
  FTL_NOTHING_TO_DO = 3,
  FTL_NO_SPACE = -1,
  FTL_BAD_ARGUMENT = -2,
  FTL_DATA_DAMAGED = -3, /* stored data does not match its checksum; it is not returned */
  FTL_NOT_FORMATTED = -4
} ftl_status_t;

/* One log entry, 24 bytes. The checksum is written last and makes the entry count. */
typedef struct {
  uint32_t sequence;
  uint16_t logical_block;  /* FTL_NONE: only reports the wear of a physical block */
  uint16_t physical_block;
  uint32_t erase_count;
  uint32_t data_crc;
  uint32_t spare;
  uint32_t crc;
} ftl_record_t;

/* Written when a log area is complete. The newest area with a valid header is used. */
typedef struct {
  uint32_t magic, generation, erase_count, crc;
} ftl_header_t;

#define FTL_NONE 0xFFFFu

/* The chip. Programming can only clear bits; only an erase sets them again. */
typedef struct {
  uint8_t data[FTL_PHYSICAL_BLOCKS][FTL_PAGES_PER_BLOCK][FTL_PAGE_BYTES];
  ftl_header_t header[FTL_LOG_AREAS];
  ftl_record_t log[FTL_LOG_AREAS][FTL_LOG_RECORDS];
  /* For tests: the supply fails halfway through this operation (0 = never). */
  uint32_t fail_at_operation, operations;
  bool dead;
  uint32_t true_erases[FTL_PHYSICAL_BLOCKS + FTL_LOG_AREAS]; /* what really happened, for tests only */
} flash_t;

/* Working memory. All of it is lost at a power cut and rebuilt by ftl_mount. */
typedef struct {
  flash_t *flash;
  int16_t mapping[FTL_LOGICAL_BLOCKS];
  uint32_t data_crc[FTL_LOGICAL_BLOCKS];
  uint32_t erase_count[FTL_PHYSICAL_BLOCKS];
  uint32_t next_sequence, generation, log_erases[FTL_LOG_AREAS];
  uint16_t log_used;
  uint8_t log_area;
} ftl_t;

void flash_factory_new(flash_t *flash);
void flash_power_on(flash_t *flash);
bool flash_program(flash_t *flash, void *where, const void *what, size_t length);
ftl_status_t ftl_format(ftl_t *ftl, flash_t *flash);
ftl_status_t ftl_mount(ftl_t *ftl, flash_t *flash);
ftl_status_t ftl_read(const ftl_t *ftl, uint16_t logical_block, uint16_t page, uint8_t out[FTL_PAGE_BYTES]);
ftl_status_t ftl_write(ftl_t *ftl, uint16_t logical_block, uint16_t page, const uint8_t in[FTL_PAGE_BYTES]);
ftl_status_t ftl_level_wear(ftl_t *ftl, uint32_t gap);
uint32_t ftl_crc32(const void *data, size_t length);
#endif
