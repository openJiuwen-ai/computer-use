// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
#pragma once

#include <stddef.h>
#include <stdint.h>

// Output is the 128-byte encrypted credential block followed by a key_size-byte public value.
int ard_login_response(uint32_t generator, const uint8_t *prime, const uint8_t *peer, size_t key_size,
                       const char *account, const uint8_t *password, size_t password_size, uint8_t *output);
