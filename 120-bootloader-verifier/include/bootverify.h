#ifndef BOOTVERIFY_H
#define BOOTVERIFY_H
#include <stddef.h>
#include <stdint.h>
#include <openssl/evp.h>
#define BV_HEADER_SIZE 56u
#define BV_SHA256_SIZE 32u
typedef enum { BV_OK=0,BV_BAD_ARGUMENT,BV_BAD_FORMAT,BV_BAD_LENGTH,BV_BAD_KEY,BV_BAD_SIGNATURE,BV_BAD_DIGEST,BV_BAD_VERSION,BV_BAD_ADDRESS,BV_CRYPTO_ERROR } bv_status_t;
typedef struct { uint32_t region_start,region_size,min_version; } bv_policy_t;
typedef struct { uint32_t version,load_address,entry_address,payload_length; uint8_t digest[32]; } bv_manifest_t;
bv_status_t bv_parse_header(const uint8_t *blob,size_t blob_len,bv_manifest_t *out);
bv_status_t bv_verify_blob(const uint8_t *blob,size_t blob_len,EVP_PKEY *public_key,const bv_policy_t *policy,bv_manifest_t *verified);
const char *bv_status_string(bv_status_t status);
#endif
