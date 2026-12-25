// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

/// Fixed signature for Darwin's variadic shm_open.
int CUCreateFrameRing(const char *name);

/// Make state transitions visible to other mappings before updating pixels.
void CUFrameRingFence(void);
