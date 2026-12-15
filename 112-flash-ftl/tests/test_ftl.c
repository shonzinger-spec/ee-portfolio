#include "ftl.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static void fill(uint8_t *p,uint8_t v){memset(p,v,FTL_PAGE_BYTES);}
int main(void){ftl_t f;uint8_t a[FTL_PAGE_BYTES],b[FTL_PAGE_BYTES],out[FTL_PAGE_BYTES];unsigned i;
 ftl_init(&f);fill(a,0xA5);fill(b,0x5A);
 assert(ftl_write(&f,0,0,a)==FTL_OK);assert(ftl_write(&f,1,0,b)==FTL_OK);
 ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK&&memcmp(out,a,sizeof a)==0);assert(ftl_read(&f,1,0,out)==FTL_OK&&memcmp(out,b,sizeof b)==0);
 // Power loss immediately after spare-block erase leaves old mapping intact.
 ftl_set_power_cut(&f,FTL_CUT_AFTER_ERASE);fill(a,0x44);assert(ftl_write(&f,0,0,a)==FTL_POWER_CUT);ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK);fill(a,0xA5);assert(memcmp(out,a,sizeof a)==0);
 // Power loss after data copy must preserve prior committed mapping.
 ftl_set_power_cut(&f,FTL_CUT_AFTER_DATA);fill(a,0x33);assert(ftl_write(&f,0,0,a)==FTL_POWER_CUT);ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK);fill(a,0xA5);assert(memcmp(out,a,sizeof a)==0);
 // Torn journal body is ignored during recovery.
 fill(a,0x33);ftl_set_power_cut(&f,FTL_CUT_AFTER_RECORD_BODY);assert(ftl_write(&f,0,0,a)==FTL_POWER_CUT);ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK);fill(a,0xA5);assert(memcmp(out,a,sizeof a)==0);
 // Committed mapping survives recovery and per-logical sequence selection.
 fill(a,0x3C);assert(ftl_write(&f,0,0,a)==FTL_OK);ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK&&memcmp(out,a,sizeof a)==0);assert(ftl_read(&f,1,0,out)==FTL_OK&&memcmp(out,b,sizeof b)==0);
 // CRC-invalid latest record cannot replace the last valid mapping.
 f.journal[f.journal_used-1].crc^=1;ftl_recover(&f);assert(ftl_read(&f,0,0,out)==FTL_OK);fill(a,0xA5);assert(memcmp(out,a,sizeof a)==0);
 // Static wear leveling relocates cold data to the high-wear free block.
 f.erase_count[7]=20;assert(ftl_static_wear_level_step(&f,5)==FTL_OK);assert(ftl_read(&f,1,0,out)==FTL_OK&&memcmp(out,b,sizeof b)==0);
 for(i=0;i<FTL_PAGE_BYTES;i++)assert(out[i]==0x5A);
 assert(ftl_read(&f,FTL_LOGICAL_BLOCKS,0,out)==FTL_BAD_ARGUMENT);
 puts("PASS: flash FTL recovery, mapping, wear leveling");return 0;}
