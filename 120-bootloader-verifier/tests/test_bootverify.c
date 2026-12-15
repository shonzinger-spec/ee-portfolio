#include "bootverify.h"
#include <assert.h>
#include <openssl/rsa.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static void put16(uint8_t*p,uint16_t v){p[0]=(uint8_t)(v>>8);p[1]=(uint8_t)v;}
static void put32(uint8_t*p,uint32_t v){p[0]=(uint8_t)(v>>24);p[1]=(uint8_t)(v>>16);p[2]=(uint8_t)(v>>8);p[3]=(uint8_t)v;}
static EVP_PKEY *make_key(void){EVP_PKEY_CTX*c=EVP_PKEY_CTX_new_from_name(NULL,"RSA",NULL);EVP_PKEY*k=NULL;assert(c&&EVP_PKEY_keygen_init(c)>0&&EVP_PKEY_CTX_set_rsa_keygen_bits(c,2048)>0&&EVP_PKEY_generate(c,&k)>0);EVP_PKEY_CTX_free(c);return k;}
static uint8_t *make_blob(EVP_PKEY*k,const uint8_t*payload,size_t plen,uint32_t ver,uint32_t load,size_t*outlen){uint8_t*b;unsigned int dl=0;size_t sl=(size_t)EVP_PKEY_get_size(k),siglen=sl;EVP_MD_CTX*c;EVP_PKEY_CTX*pc=NULL;*outlen=BV_HEADER_SIZE+plen+sl;b=calloc(1,*outlen);assert(b);memcpy(b,"FWUP",4);put16(b+4,1);put16(b+6,0);put32(b+8,ver);put32(b+12,load);put32(b+16,load+4);put32(b+20,(uint32_t)plen);assert(EVP_Digest(payload,plen,b+24,&dl,EVP_sha256(),NULL)==1&&dl==32);memcpy(b+BV_HEADER_SIZE,payload,plen);c=EVP_MD_CTX_new();assert(c&&EVP_DigestSignInit(c,&pc,EVP_sha256(),NULL,k)==1);assert(EVP_PKEY_CTX_set_rsa_padding(pc,RSA_PKCS1_PSS_PADDING)>0&&EVP_PKEY_CTX_set_rsa_pss_saltlen(pc,RSA_PSS_SALTLEN_DIGEST)>0);assert(EVP_DigestSign(c,b+BV_HEADER_SIZE+plen,&siglen,b,BV_HEADER_SIZE)==1&&siglen==sl);EVP_MD_CTX_free(c);return b;}
int main(void){EVP_PKEY*k=make_key();uint8_t payload[64],*blob;size_t n;bv_manifest_t m;bv_policy_t policy={0x08000000u,0x00100000u,7};memset(payload,0x5a,sizeof payload);blob=make_blob(k,payload,sizeof payload,8,0x08010000u,&n);assert(bv_verify_blob(blob,n,k,&policy,&m)==BV_OK&&m.version==8);
 blob[BV_HEADER_SIZE+3]^=1;assert(bv_verify_blob(blob,n,k,&policy,NULL)==BV_BAD_DIGEST);blob[BV_HEADER_SIZE+3]^=1;
 blob[n-1]^=1;assert(bv_verify_blob(blob,n,k,&policy,NULL)==BV_BAD_SIGNATURE);blob[n-1]^=1;
 policy.min_version=9;assert(bv_verify_blob(blob,n,k,&policy,NULL)==BV_BAD_VERSION);policy.min_version=7;
 policy.region_size=0x100;assert(bv_verify_blob(blob,n,k,&policy,NULL)==BV_BAD_ADDRESS);
 assert(bv_verify_blob(blob,BV_HEADER_SIZE-1,k,&policy,NULL)==BV_BAD_LENGTH);free(blob);EVP_PKEY_free(k);puts("PASS: SHA-256/RSA-PSS boot image authorization gates");return 0;}
