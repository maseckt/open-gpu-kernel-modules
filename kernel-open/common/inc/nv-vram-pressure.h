/*
 * SPDX-FileCopyrightText: Copyright (c) 2026 Kai Krakow
 * SPDX-License-Identifier: MIT
 *
 * Permission is hereby granted, free of charge, to any person obtaining a
 * copy of this software and associated documentation files (the "Software"),
 * to deal in the Software without restriction, including without limitation
 * the rights to use, copy, modify, merge, publish, distribute, sublicense,
 * and/or sell copies of the Software, and to permit persons to whom the
 * Software is furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
 * THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
 * FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
 * DEALINGS IN THE SOFTWARE.
 */

/*
 * Diagnostic counters for video memory pressure, shown in
 * /proc/driver/nvidia/vram_pressure and fix_hits. A path hit alone
 * does not establish memory exhaustion or successful recovery.
 *
 * This header has two identical copies: src/common/sdk/nvidia/inc for RM
 * and kernel-open/common/inc for the kernel modules.
 */

#ifndef _NV_VRAM_PRESSURE_H_
#define _NV_VRAM_PRESSURE_H_

#if defined(NV_PRESSURE_COUNTERS) && NV_PRESSURE_COUNTERS
#include <nvtypes.h>
#include <nv-kernel-interface-api.h>

#define NV_PRESSURE_LIST(X) \
    X(VIDMEM_NO_MEMORY, vidmem_no_memory) \
    X(VIDMEM_HARD_LIMIT, vidmem_hard_limit) \
    X(SYSMEM_PAGE_RETRY, sysmem_page_retry) \
    X(SYSMEM_RETRY_OK, sysmem_retry_ok) \
    X(SYSMEM_RETRY_FAIL, sysmem_retry_fail) \
    X(DMA_MAP_FAIL, dma_map_fail) \
    X(DMA_UNMAP_FAIL, dma_unmap_fail) \
    X(DMA_UNMAP_MISS, dma_unmap_miss) \
    X(DMA_RESIDUAL_VM, dma_residual_vm) \
    X(GEM_SYSMEM_FALLBACK, gem_sysmem_fallback) \
    X(GEM_SYSMEM_ALLOC_OK, gem_sysmem_alloc_ok) \
    X(GEM_SYSMEM_ALLOC_FAIL, gem_sysmem_alloc_fail) \
    X(GEM_SYSMEM_HANDLE_OK, gem_sysmem_handle_ok) \
    X(GEM_ALLOC_FAIL, gem_alloc_fail) \
    X(SYSMEM_BLOCK, sysmem_block) \
    X(SYSMEM_BLOCK_FALLBACK, sysmem_block_fallback) \
    X(SYSMEM_BLOCK_RESERVE, sysmem_block_reserve) \
    X(SYSMEM_BLOCK_TAIL, sysmem_block_tail) \
    X(PAGE_POOL_TRIM, page_pool_trim)

#define NV_FIX_LIST(X) \
    X(SEMSURF_WAITER_KEPT, semsurf_waiter_kept) \
    X(SHIFTED_UNMAP, shifted_unmap) \
    X(SHIFTED_UNMAP_OK, shifted_unmap_ok) \
    X(SHIFTED_UNMAP_FAIL, shifted_unmap_fail)

#define NV_PRESSURE_ENUM(id, name) NV_VRAM_PRESSURE_##id,
typedef enum
{
    NV_PRESSURE_LIST(NV_PRESSURE_ENUM)
    NV_FIX_LIST(NV_PRESSURE_ENUM)
    NV_VRAM_PRESSURE_EVENT_COUNT
} nv_vram_pressure_event_t;
#undef NV_PRESSURE_ENUM

/* Count one event of the given kind involving the given number of bytes. */
void NV_API_CALL os_vram_pressure_event(NvU32 event, NvU64 bytes);

/* Read one counter: events, bytes and the time of the last event in ns. */
void NV_API_CALL os_vram_pressure_get(NvU32 event, NvU64 *count, NvU64 *bytes,
                                      NvU64 *last_ns);

#define NV_PRESSURE_EVENT(id, bytes) os_vram_pressure_event(NV_VRAM_PRESSURE_##id, (bytes))
#else
#define NV_PRESSURE_EVENT(id, bytes) ((void)0)
#endif

#endif /* _NV_VRAM_PRESSURE_H_ */
