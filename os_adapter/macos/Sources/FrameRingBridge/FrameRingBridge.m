// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#include "FrameRingBridge.h"
#include <fcntl.h>
#include <stdatomic.h>
#include <sys/mman.h>

int CUCreateFrameRing(const char *name) {
    return shm_open(name, O_CREAT | O_EXCL | O_RDWR, 0600);
}

void CUFrameRingFence(void) {
    atomic_thread_fence(memory_order_seq_cst);
}
