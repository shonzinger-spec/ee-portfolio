#ifndef FTL_H
#define FTL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FTL_LOGICAL_BLOCKS 4
#define FTL_PHYSICAL_BLOCKS 8
#define FTL_PAGES_PER_BLOCK 8
#define FTL_PAGE_BYTES 32
#define FTL_JOURNAL_RECORDS 256
#define FTL_ERASED_BYTE 0xFFu

typedef enum { FTL_OK=0, FTL_POWER_CUT=1, FTL_NO_SPACE=-1, FTL_BAD_ARGUMENT=-2, FTL_JOURNAL_FULL=-3, FTL_VERIFY_ERROR=-4 } ftl_status_t;
typedef enum { FTL_CUT_NONE=0, FTL_CUT_AFTER_ERASE, FTL_CUT_AFTER_DATA, FTL_CUT_AFTER_RECORD_BODY } ftl_cut_t;

typedef struct {
  uint32_t magic, sequence;
  uint16_t logical_block, physical_block;
  uint32_t crc;
  uint8_t committed;
} ftl_journal_record_t;

typedef struct {
  uint8_t data[FTL_PHYSICAL_BLOCKS][FTL_PAGES_PER_BLOCK][FTL_PAGE_BYTES];
  uint32_t erase_count[FTL_PHYSICAL_BLOCKS];
  ftl_journal_record_t journal[FTL_JOURNAL_RECORDS];
  int16_t mapping[FTL_LOGICAL_BLOCKS];
  uint32_t next_sequence;
  uint16_t journal_used;
  ftl_cut_t cut;
} ftl_t;

void ftl_init(ftl_t *ftl);
void ftl_recover(ftl_t *ftl);
void ftl_set_power_cut(ftl_t *ftl, ftl_cut_t cut);
ftl_status_t ftl_read(const ftl_t *ftl,uint16_t logical_block,uint16_t page,uint8_t out[FTL_PAGE_BYTES]);
ftl_status_t ftl_write(ftl_t *ftl,uint16_t logical_block,uint16_t page,const uint8_t in[FTL_PAGE_BYTES]);
ftl_status_t ftl_static_wear_level_step(ftl_t *ftl,uint32_t threshold);
uint32_t ftl_crc32(const uint8_t *data,size_t length);
#endif
