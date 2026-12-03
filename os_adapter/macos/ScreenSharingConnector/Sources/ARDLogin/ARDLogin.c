// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
#include "ARDLogin.h"
#include <CommonCrypto/CommonCryptor.h>
#include <CommonCrypto/CommonDigest.h>
#include <Security/Security.h>
#include <stdlib.h>
#include <string.h>

// Apple publishes SecDH.h in its Security sources but omits it from recent SDK headers.
// Weak imports let the application report an unsupported OS before using a credential.
typedef struct OpaqueSecDHContext *DHContext;
extern OSStatus SecDHCreate(uint32_t, const uint8_t *, size_t, uint32_t, const uint8_t *, size_t, DHContext *)
    __attribute__((weak_import));
extern OSStatus SecDHGenerateKeypair(DHContext, uint8_t *, size_t *) __attribute__((weak_import));
extern OSStatus SecDHComputeKey(DHContext, const uint8_t *, size_t, uint8_t *, size_t *) __attribute__((weak_import));
extern void SecDHDestroy(DHContext) __attribute__((weak_import));

int ard_login_response(uint32_t generator, const uint8_t *prime, const uint8_t *peer, size_t key_size,
                       const char *account, const uint8_t *password, size_t password_size, uint8_t *output) {
    if (!SecDHCreate || !SecDHGenerateKeypair || !SecDHComputeKey || !SecDHDestroy) return -1;
    size_t name_size = strlen(account);
    if (key_size < 128 || key_size > 1024 || name_size >= 64 || password_size >= 64) return -2;
    uint8_t secret[1024] = {0}, credentials[128], digest[CC_MD5_DIGEST_LENGTH];
    DHContext context = NULL;
    int result = -3;
    size_t pub_size = key_size, secret_size = key_size, written = 0;
    if (SecDHCreate(generator, prime, key_size, 0, NULL, 0, &context) != errSecSuccess) goto done;
    uint8_t *public_value = output + sizeof(credentials);
    if (SecDHGenerateKeypair(context, public_value, &pub_size) != errSecSuccess || pub_size > key_size) goto done;
    memmove(public_value + key_size - pub_size, public_value, pub_size);
    memset(public_value, 0, key_size - pub_size);
    if (SecDHComputeKey(context, peer, key_size, secret, &secret_size) != errSecSuccess || !secret_size ||
        secret_size > key_size) goto done;
    memmove(secret + key_size - secret_size, secret, secret_size);
    memset(secret, 0, key_size - secret_size);
    // RFB security type 30 specifies MD5 and AES-128-ECB for this fixed-size login block.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    CC_MD5(secret, (CC_LONG)key_size, digest);
#pragma clang diagnostic pop
    if (SecRandomCopyBytes(kSecRandomDefault, sizeof(credentials), credentials) != errSecSuccess) goto done;
    memcpy(credentials, account, name_size + 1);
    memcpy(credentials + 64, password, password_size);
    credentials[64 + password_size] = 0;
    if (CCCrypt(kCCEncrypt, kCCAlgorithmAES, kCCOptionECBMode, digest, sizeof(digest), NULL, credentials,
                sizeof(credentials), output, sizeof(credentials), &written) == kCCSuccess &&
        written == sizeof(credentials)) result = 0;
done:
    if (context) SecDHDestroy(context);
    memset_s(secret, sizeof(secret), 0, sizeof(secret));
    memset_s(credentials, sizeof(credentials), 0, sizeof(credentials));
    memset_s(digest, sizeof(digest), 0, sizeof(digest));
    return result;
}
