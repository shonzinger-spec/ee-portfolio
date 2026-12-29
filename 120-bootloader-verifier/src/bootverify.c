#include "bootverify.h"
#include <openssl/crypto.h>
#include <openssl/rsa.h>
#include <openssl/sha.h>
#include <string.h>

static uint16_t be16(const uint8_t *p){return(uint16_t)(((uint16_t)p[0]<<8)|p[1]);}
static uint32_t be32(const uint8_t *p){return((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];}
bv_status_t bv_parse_header(const uint8_t *b,size_t n,bv_manifest_t *m){if(!b||!m)return BV_BAD_ARGUMENT;if(n<BV_HEADER_SIZE)return BV_BAD_LENGTH;if(memcmp(b,"FWUP",4)!=0||be16(b+4)!=1||be16(b+6)!=0)return BV_BAD_FORMAT;m->version=be32(b+8);m->load_address=be32(b+12);m->entry_address=be32(b+16);m->payload_length=be32(b+20);memcpy(m->digest,b+24,32);return BV_OK;}
static void canonical_header(const uint8_t *src,uint8_t dst[BV_HEADER_SIZE]){memcpy(dst,src,BV_HEADER_SIZE);}
bv_status_t bv_verify_blob(const uint8_t *b,size_t n,EVP_PKEY *key,const bv_policy_t *p,bv_manifest_t *verified){bv_manifest_t m;size_t sig_len,expected;const uint8_t *payload,*sig;uint8_t digest[EVP_MAX_MD_SIZE],header[BV_HEADER_SIZE];unsigned int digest_len=0;uint64_t region_end,image_end;EVP_MD_CTX *ctx=NULL;EVP_PKEY_CTX *pkctx=NULL;bv_status_t status;
 if(!b||!key||!p)return BV_BAD_ARGUMENT;
 status=bv_parse_header(b,n,&m);if(status!=BV_OK)return status;
 if(EVP_PKEY_base_id(key)!=EVP_PKEY_RSA||EVP_PKEY_get_bits(key)<2048)return BV_BAD_KEY;
 sig_len=(size_t)EVP_PKEY_get_size(key);if(m.payload_length==0||m.payload_length>SIZE_MAX-BV_HEADER_SIZE-sig_len)return BV_BAD_LENGTH;expected=BV_HEADER_SIZE+(size_t)m.payload_length+sig_len;if(n!=expected)return BV_BAD_LENGTH;
 if(m.version<p->min_version)return BV_BAD_VERSION;
 region_end=(uint64_t)p->region_start+p->region_size;image_end=(uint64_t)m.load_address+m.payload_length;if(!p->region_size||m.load_address<p->region_start||image_end>region_end||image_end>UINT32_MAX+1ull||m.entry_address<m.load_address||m.entry_address>=image_end)return BV_BAD_ADDRESS;
 payload=b+BV_HEADER_SIZE;sig=payload+m.payload_length;
 if(EVP_Digest(payload,m.payload_length,digest,&digest_len,EVP_sha256(),NULL)!=1||digest_len!=BV_SHA256_SIZE)return BV_CRYPTO_ERROR;
 if(CRYPTO_memcmp(digest,m.digest,BV_SHA256_SIZE)!=0)return BV_BAD_DIGEST;
 canonical_header(b,header);ctx=EVP_MD_CTX_new();if(!ctx)return BV_CRYPTO_ERROR;
 if(EVP_DigestVerifyInit(ctx,&pkctx,EVP_sha256(),NULL,key)!=1||EVP_PKEY_CTX_set_rsa_padding(pkctx,RSA_PKCS1_PSS_PADDING)<=0||EVP_PKEY_CTX_set_rsa_pss_saltlen(pkctx,RSA_PSS_SALTLEN_DIGEST)<=0){status=BV_CRYPTO_ERROR;goto done;}
 if(EVP_DigestVerify(ctx,sig,sig_len,header,sizeof header)!=1){status=BV_BAD_SIGNATURE;goto done;}
 if(verified)*verified=m;
 status=BV_OK;
done:EVP_MD_CTX_free(ctx);OPENSSL_cleanse(digest,sizeof digest);OPENSSL_cleanse(header,sizeof header);return status;}
const char *bv_status_string(bv_status_t s){switch(s){case BV_OK:return"ok";case BV_BAD_ARGUMENT:return"bad argument";case BV_BAD_FORMAT:return"bad format";case BV_BAD_LENGTH:return"bad length";case BV_BAD_KEY:return"bad key";case BV_BAD_SIGNATURE:return"bad signature";case BV_BAD_DIGEST:return"bad digest";case BV_BAD_VERSION:return"rollback rejected";case BV_BAD_ADDRESS:return"address rejected";default:return"cryptographic error";}}
