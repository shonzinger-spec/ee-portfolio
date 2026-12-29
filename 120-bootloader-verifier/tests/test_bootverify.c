/* The verifier is compiled into this file so that the tests can change the image in memory
 * between its cryptographic steps, as faulty or hostile external flash could. */
#undef NDEBUG
#include <assert.h>
#include <openssl/evp.h>
#include <openssl/rsa.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t *swap_target;
static uint8_t swap_header[56];

static void swap_now(void)
{
    if (swap_target) {
        memcpy(swap_target, swap_header, sizeof swap_header);
    }
}

static int hooked_digest(const void *data, size_t n, unsigned char *md, unsigned int *size,
                         const EVP_MD *type, ENGINE *impl)
{
    const int result = EVP_Digest(data, n, md, size, type, impl);
    swap_now();
    return result;
}

static int hooked_verify(EVP_MD_CTX *ctx, const unsigned char *sig, size_t sig_len,
                         const unsigned char *data, size_t n)
{
    swap_now();
    return EVP_DigestVerify(ctx, sig, sig_len, data, n);
}

#define EVP_Digest hooked_digest
#define EVP_DigestVerify hooked_verify
#include BOOTVERIFY_SOURCE
#undef EVP_Digest
#undef EVP_DigestVerify

enum { PAYLOAD = 64 };
#define LOAD 0x08010000u
#define ENTRY (LOAD + 4u)

static const bv_policy_t POLICY = {0x08000000u, 0x00100000u, 7};

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24);
    p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);
    p[3] = (uint8_t)v;
}

static EVP_PKEY *make_key(int bits)
{
    EVP_PKEY *key = NULL;
    EVP_PKEY_CTX *ctx = EVP_PKEY_CTX_new_from_name(NULL, "RSA", NULL);
    assert(ctx && EVP_PKEY_keygen_init(ctx) > 0);
    assert(EVP_PKEY_CTX_set_rsa_keygen_bits(ctx, bits) > 0 && EVP_PKEY_generate(ctx, &key) > 0);
    EVP_PKEY_CTX_free(ctx);
    return key;
}

typedef struct {
    EVP_PKEY *key;
    uint32_t version, load, entry;
    size_t payload_len;
    uint8_t flags, fill;
    int padding, salt;
} image_t;

static image_t good_image(EVP_PKEY *key)
{
    const image_t image = {key, 8, LOAD, ENTRY, PAYLOAD, 0, 0x5a, RSA_PKCS1_PSS_PADDING,
                           RSA_PSS_SALTLEN_DIGEST};
    return image;
}

/* Build and correctly sign whatever the fields say, valid or not. */
static uint8_t *build(const image_t *image, size_t *n)
{
    size_t sig_len = (size_t)EVP_PKEY_get_size(image->key);
    unsigned int digest_len = 0;
    EVP_PKEY_CTX *pkctx = NULL;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    uint8_t *b;

    *n = BV_HEADER_SIZE + image->payload_len + sig_len;
    b = calloc(1, *n);
    assert(b && ctx);
    memcpy(b, "FWUP", 4);
    b[5] = 1;
    b[7] = image->flags;
    put32(b + 8, image->version);
    put32(b + 12, image->load);
    put32(b + 16, image->entry);
    put32(b + 20, (uint32_t)image->payload_len);
    memset(b + BV_HEADER_SIZE, image->fill, image->payload_len);
    assert(EVP_Digest(b + BV_HEADER_SIZE, image->payload_len, b + 24, &digest_len, EVP_sha256(), NULL) == 1);
    assert(EVP_DigestSignInit(ctx, &pkctx, EVP_sha256(), NULL, image->key) == 1);
    assert(EVP_PKEY_CTX_set_rsa_padding(pkctx, image->padding) > 0);
    if (image->padding == RSA_PKCS1_PSS_PADDING) {
        assert(EVP_PKEY_CTX_set_rsa_pss_saltlen(pkctx, image->salt) > 0);
    }
    assert(EVP_DigestSign(ctx, b + BV_HEADER_SIZE + image->payload_len, &sig_len, b, BV_HEADER_SIZE) == 1);
    EVP_MD_CTX_free(ctx);
    return b;
}

static void expect(const image_t *image, const bv_policy_t *policy, bv_status_t want)
{
    size_t n;
    uint8_t *b = build(image, &n);
    bv_manifest_t m;
    memset(&m, 0xee, sizeof m);
    assert(bv_verify_blob(b, n, image->key, policy, &m) == want);
    if (want == BV_OK) {
        assert(m.version == image->version && m.load_address == image->load
               && m.entry_address == image->entry && m.payload_length == image->payload_len);
    } else {
        assert(m.version == 0xeeeeeeeeu); /* nothing is reported for a rejected image */
    }
    free(b);
}

static void test_signed_images_outside_policy(EVP_PKEY *key)
{
    image_t i;
    bv_policy_t p;
    const uint32_t end = POLICY.region_start + POLICY.region_size;

    i = good_image(key); expect(&i, &POLICY, BV_OK);
    i.version = 7; expect(&i, &POLICY, BV_OK);
    i.version = 6; expect(&i, &POLICY, BV_BAD_VERSION);
    i = good_image(key); i.flags = 1; expect(&i, &POLICY, BV_BAD_FORMAT);
    i = good_image(key); i.payload_len = 0; expect(&i, &POLICY, BV_BAD_LENGTH);

    i = good_image(key); i.load = i.entry = POLICY.region_start; expect(&i, &POLICY, BV_OK);
    i.load -= 1; expect(&i, &POLICY, BV_BAD_ADDRESS);
    i.load = i.entry = end - PAYLOAD; expect(&i, &POLICY, BV_OK);
    i.load += 1; i.entry += 1; expect(&i, &POLICY, BV_BAD_ADDRESS);
    i = good_image(key); i.entry = LOAD - 1; expect(&i, &POLICY, BV_BAD_ADDRESS);
    i.entry = LOAD + PAYLOAD - 1; expect(&i, &POLICY, BV_OK);
    i.entry = LOAD + PAYLOAD; expect(&i, &POLICY, BV_BAD_ADDRESS);

    /* An image that would wrap past the top of the 32-bit address space. */
    p.region_start = 0xffffff00u; p.region_size = 0x200u; p.min_version = 0;
    i.load = i.entry = 0xffffffffu - PAYLOAD + 1; expect(&i, &p, BV_OK);
    i.load += 1; i.entry += 1; expect(&i, &p, BV_BAD_ADDRESS);
    p = POLICY; p.region_size = 0; i = good_image(key); expect(&i, &p, BV_BAD_ADDRESS);
}

static void test_keys_and_signature_schemes(EVP_PKEY *key)
{
    EVP_PKEY *other = make_key(2048), *small = make_key(1024);
    image_t i = good_image(key);
    size_t n;
    uint8_t *b = build(&i, &n);
    assert(bv_verify_blob(b, n, other, &POLICY, NULL) == BV_BAD_SIGNATURE);
    free(b);
    i = good_image(small); expect(&i, &POLICY, BV_BAD_KEY);
    i = good_image(key); i.salt = 20; expect(&i, &POLICY, BV_BAD_SIGNATURE);
    i = good_image(key); i.padding = RSA_PKCS1_PADDING; expect(&i, &POLICY, BV_BAD_SIGNATURE);
    EVP_PKEY_free(other);
    EVP_PKEY_free(small);
}

static void test_every_changed_byte_and_length(EVP_PKEY *key)
{
    const image_t i = good_image(key);
    size_t n, k;
    uint8_t *b = build(&i, &n), *longer = calloc(1, n + 1);
    assert(longer);
    for (k = 0; k < n; ++k) {
        b[k] ^= 1;
        assert(bv_verify_blob(b, n, key, &POLICY, NULL) != BV_OK);
        if (k >= BV_HEADER_SIZE && k < BV_HEADER_SIZE + PAYLOAD) {
            assert(bv_verify_blob(b, n, key, &POLICY, NULL) == BV_BAD_DIGEST);
        } else if (k >= 8 && (k < 20 || k >= 24)) {
            assert(bv_verify_blob(b, n, key, &POLICY, NULL) == BV_BAD_SIGNATURE);
        }
        b[k] ^= 1;
    }
    for (k = 0; k < n; ++k) {
        /* Exact-size copies let a sanitizer see any read past the end. */
        uint8_t *cut = malloc(k ? k : 1);
        assert(cut);
        memcpy(cut, b, k);
        assert(bv_verify_blob(cut, k, key, &POLICY, NULL) == BV_BAD_LENGTH);
        free(cut);
    }
    memcpy(longer, b, n);
    assert(bv_verify_blob(longer, n + 1, key, &POLICY, NULL) == BV_BAD_LENGTH);
    assert(bv_verify_blob(NULL, n, key, &POLICY, NULL) == BV_BAD_ARGUMENT);
    free(longer);
    free(b);
}

static void test_header_changed_during_verification(EVP_PKEY *key)
{
    image_t i = good_image(key);
    size_t n;
    unsigned int digest_len;
    uint8_t *b = build(&i, &n), forged[BV_HEADER_SIZE];
    bv_manifest_t m;

    /* Forged header and payload first; the genuine header appears for the signature check. */
    memcpy(swap_header, b, BV_HEADER_SIZE);
    memset(b + BV_HEADER_SIZE, 0x66, PAYLOAD);
    put32(b + 8, 99);
    assert(EVP_Digest(b + BV_HEADER_SIZE, PAYLOAD, b + 24, &digest_len, EVP_sha256(), NULL) == 1);
    memcpy(forged, b, BV_HEADER_SIZE);
    swap_target = b;
    assert(bv_verify_blob(b, n, key, &POLICY, &m) == BV_BAD_SIGNATURE);
    swap_target = NULL;
    free(b);

    /* The reverse order must report only the genuine manifest. */
    b = build(&i, &n);
    memcpy(swap_header, forged, BV_HEADER_SIZE);
    swap_target = b;
    assert(bv_verify_blob(b, n, key, &POLICY, &m) == BV_OK && m.version == 8);
    swap_target = NULL;
    free(b);
}

int main(void)
{
    EVP_PKEY *key = make_key(2048);
    test_signed_images_outside_policy(key);
    test_keys_and_signature_schemes(key);
    test_every_changed_byte_and_length(key);
    test_header_changed_during_verification(key);
    EVP_PKEY_free(key);
    puts("PASS: SHA-256/RSA-PSS boot image authorization gates");
    return 0;
}
