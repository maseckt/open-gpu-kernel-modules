# Patch guide

[Overview](README.md) · [Test coverage](TESTING.md) · [Release history](CHANGELOG.md)

## Selected fixes from kakra's 620.85.02 series

This branch starts at `experimental` revision 12 (`b4276114`). The following
patch numbers refer to the [pinned export by kakra](https://github.com/kakra/ogkm-experimental/tree/c507de9952313bd4a9220337251f4d6b431beb0b/patches/620.85.02)
([driver snapshot](https://github.com/kakra/open-gpu-kernel-modules/tree/4d60f3cbe707e5862213ffe4af8466c44d7c01d6)).
The export credits [gulafaran/patches](https://github.com/gulafaran/open-gpu-kernel-modules/tree/patches)
as the source or intermediate series. Author names below follow the exported
patch headers. The patches in this table also credit Claude Opus 5.5 as co-author.

| Export | Author | Change and local differences |
| --- | --- | --- |
| 0032 | Tom Englund | Save the GEM owner's module before dropping the import reference. Release the module after GEM cleanup. |
| 0035 | Tom Englund | Preserve caller-owned ranges when static BAR1 reference acquisition fails. |
| 0036 | Tom Englund | Create physical maps on demand and retire empty maps on error or last unmap. |
| 0046 | Tom Englund | Return error pointers for invalid PRIME sizes and allocation failure. Also reject zero before computing the inclusive limit. |
| 0047 | Tom Englund | Propagate semaphore wait setup errors, replace binary syncobj fences and unwind unused timeline chains. Locally return `-ENOMEM` for wait allocation failure. |
| 0055 (partial) | Tom Englund | Balance `FMT_CTM` property blob references across plane duplication and destruction. Keep existing acceptance rules for CRTC color properties with an active plane pipeline. |
| 0079 (partial) | Tom Englund | Check MemoryMapper worker allocation before use. Locally check lock creation and destroy the lock on dependency failure. Worker and waiter lifetime changes, including VeilSilence's 0138 atomic annotation, remain deferred. |
| 0081 | Tom Englund | Free the CE completion event before ending channel transfers. Require both callback enablement and successful event setup; a HAL stub can return success without registering an event. |
| 0090 | Tom Englund, [NVIDIA issue #1418](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1418) | Remember the engine list under its insertion lock and drain active notifications on that same list during unregister. |
| 0100 | lain, [NVIDIA #1426](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1426) | Start with an empty result and acquire the reuse reference after range allocation. Keep the existing error reporting at both call sites. |
| 0111 | Tom Englund | Release the fired VRR cursor unstall timer. |
| 0112 | Tom Englund | Release fired post-flip IMP and GPU/CPU time refresh timers before clearing or replacing their handles. |
| 0124 | Tom Englund | Reclaim queued flips on NVKMS apply rejection after the state swap. Preserve accepted hardware flips on syncpt copy failure. This adaptation keeps the existing semaphore preflight, queues hardware and deferred events in FIFO order and tracks successful vblank acquisition per flip. |
| 0132 | Tom Englund | Bound DMA address writes by the requested page count and reject short mappings. Locally require full coverage at initial SGT registration for physical and DMA addresses too. |
| 0133 | Tom Englund | Preserve 64-bit DMA-BUF sizes and inclusive limits through KAPI and RM. Reject zero aligned sizes and page counts above the single imported submap's 32-bit capacity. |
| 0146 | VeilSilence, co-author Tom Englund | Defer display changes, MST creation and content protection events to one DRM worker. Drain it before both delayed consumers. Locally snapshot HDCP topology at dequeue into KAPI device storage and copy it into the pending display slot. Keep the existing ioctl and public KAPI layout. |
| 0158 | Tom Englund, based on DejfCold's idea in [NVIDIA #1547](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1547) | Walk parent descriptors iteratively, freeing each owned child before releasing its parent reference. Standby destruction can still recurse. |
| 0159 | Tom Englund | Preserve another semaphore waiter's auto-update when registration fails. |
| 0161 | Tom Englund | Clear the NISO surface being released, including when freeing the semaphore before the notifier. |
| 0176 | Tom Englund, [NVIDIA #1678](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1678) | Propagate the CE fault method buffer size query status. |
| 0180 | Tom Englund, [NVIDIA #1661](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1661) | Disable the output LUT and OCSC0 when the default LUT is missing and no client LUT is enabled. |
| 0181 | Tom Englund, [NVIDIA #1662](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1662) | Skip console restoration without the default LUT and still unregister the console surface. |
| 0182 | Tom Englund, [NVIDIA #1648](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1648) | Report failure if the main layer is missing during idle. |
| 0183 | Tom Englund, [NVIDIA #1632](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1632) | Normalize the IRQ mask before conversion to `NvBool`. The comment is independent of the kernel's mask position. |
| 0184 | Tom Englund, [NVIDIA issue #1668](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1668) | Return modeset lock errors. Explicitly set `-EINVAL` on duplicate or refused grants because successful lock acquisition clears the initial error. |

These are source changes under evaluation. No new VRAM reserves, allocation
backoff, mapping recovery policy or scanout fallback are enabled here.

### Host allocation changes

Source: the same pinned kakra export. These paths operate on system RAM.
Rebuild RM and kernel interfaces together: `nv_alloc_pages` gains a
`fail_fast` argument. These changes apply with tracing disabled.

| Export | Author | Scope |
| --- | --- | --- |
| 0007 | Jialin Wang, [NVIDIA #1383](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1383) | Use matching `nv_vmalloc` and `nv_vfree` for allocation tables at or above `PMD_SIZE`. |
| 0072, 0073 (partial) | Kai Krakow, co-author Claude Opus 5.5 | Restrict `__GFP_NORETRY` to discontiguous high-order allocations with a smaller-page retry. Exclude scanout carveouts. Keep the existing MMU path. |
| 0077, 0078 | Kai Krakow, co-author Claude Opus 5.5 | Avoid direct reclaim for intermediate kmalloc attempts with a vmalloc fallback. Return zeroed `os_alloc_mem` storage. |

`tests/kakra/alloc.py` and `tests/kakra/retry.py` exercise extracted
allocator paths with stubbed kernel calls. They check routing, zeroing,
failure cleanup and GFP flags. They do not measure allocation latency.

### Diagnostics branch: additional host memory experiments

These are downstream adaptations of the same kakra export. The listed
patches credit Claude Opus 5.5 as co-author. See [DIAGNOSTICS.md](DIAGNOSTICS.md)
for defaults, test limits and counter semantics.

| Export | Author | Local scope |
| --- | --- | --- |
| 0042–0043 | Tom Englund | Separate opt-ins for deferred frees and uncached pools. Restore only the uncached prefix on acquisition failure, then unwind acquired groups directly. |
| 0044 | Kai Krakow | Reserve pool capacity before metadata allocation. Use multiplication for signed page deltas. |
| 0150 (partial) | Kai Krakow | Sample GEM destruction activity. Local tracing adds file ID, compressibility and final status to evaluate 0071 and 0115–0118, including Tom Englund's 0118. No backoff or compression retry. |
| 0199–0201 | Kai Krakow | Optional block allocation, aligned cache type changes and system memory reporting. Exclude carveout, aliased, coherent and compound requests from block splitting. Gate usage gauges on pressure counters. |
| 0202 | Kai Krakow | Optional idle trimming. Revalidate demand and available budget before detaching the list and after sorting. Return selected entries if the snapshot changed. |
| 0203, 0206 (partial) | Kai Krakow | Optional buddy reserve and single-block tails. Preserve pending retry deadlines and share the swap path across orders. No CMA growth. |

0204, 0205 and 0207 are excluded. CMA and arena ownership would require
separate rollback paths and memory accounting review.

### DMA lifecycle: diagnostic adaptation of 0151–0156

The same kakra export credits veldenb via gulafaran for 0151–0153 and
Kai Krakow (kakra) for 0154–0156. The headers credit Claude Fable 5.2
on 0151 and Claude Opus 5.5 on 0152–0156 as co-authors.

- **0151–0152:** retained the existing error on a missing DMA record.
  Our server already requests aligned bounds. A gap at the requested
  start does not identify a neighboring entry as the requested remainder.
- **0153:** compare the original resource reference with the reference
  resolved for unmap when both are available. The comparison token stays
  internal; address reuse can hide a change. A mismatch emits a warning
  and does not change the selected mapping. Origin offset and length are
  recorded before BAR1 translation for all paths, including direct FBMEM.
  Both surviving fragments and the temporary unmap record inherit them.
- **0154:** count constructed virtual memory objects with a nonempty DMA
  tree at destruction. No tree walk or forced unmap. The count measures
  objects, not individual entries or leaked bytes.
- **0155–0156:** count missing DMA starts separately from resource server
  lookup misses. No per-object orphan estimate, procfs counter or silent
  success. The reason for a miss remains unknown.

All changes in this group require `NV_RM_PRESSURE_TRACE=1`. The three
warning sites (`DMA unmap miss`, `DMA owner mismatch`, `DMA residual`)
report the first 32 occurrences and subsequent powers of two per site
using 32-bit counters. They can wrap. Regenerate `RmMsg` line filters
for this checkout; revision 12 filters will miss the new locations.

### Optional pressure and fix counters (0149, 0169, 0195)

Adapted from Kai Krakow (kakra), with Claude Opus 5.5 credited as
co-author in all three patches of the pinned export. Use a clean build
with `NV_PRESSURE_COUNTERS=1` passed to make for both RM and kernel
interfaces. The default is off. This switch is independent of tracing.
Do not mix components from different builds.

With procfs available, `/proc/driver/nvidia/vram_pressure` and
`/proc/driver/nvidia/fix_hits` expose module-wide read-only totals using
the driver's standard procfs permissions. Each row has an event name,
count, cumulative bytes and monotonic timestamp in ns. Sample differences
within one module load. Fields are independent atomic samples; concurrent
updates can straddle a read or publish timestamps out of order. Bytes can
count the same request at several stages. They do not measure free VRAM.

- **0149:** distinguish `vidmem_no_memory` from `vidmem_hard_limit`,
  including early accounting failures. These are status codes, not a
  diagnosis of physical exhaustion. Count smaller-page sysmem attempts
  after retry guards, and one final constructor outcome per retried request.
  Separate DMA ioctl failures, client lookup misses and VM destruction
  with remaining DMA entries. These events can overlap.
- **GEM:** count video-to-system fallback attempts and their allocation
  outcomes. `gem_sysmem_handle_ok` requires successful GEM initialization
  and handle creation too. A system-to-system retry is excluded.
  `gem_alloc_fail` covers final KAPI allocation failure, including scanout.
  No compression retry, backoff or placement change is included.
- **0169:** `semsurf_waiter_kept` counts failure cleanup preserving an
  update-only node. Counters for recovery paths absent here are omitted.
- **0195:** `shifted_unmap` counts offset corrections accepted by the
  existing prologue. `_ok` and `_fail` record the resource server return
  status. No extension of the shifted-unmap eligibility rules from 0194.
  A successful return does not verify hardware state.

## Revision 11

- [#1278](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1278)
  by plopresti describes cleanup after partial system memory allocation.
  This fork follows [Zwannfrederick's suggestion](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1278#issuecomment-7522201554):
  return acquired groups directly, including groups taken from the pool.
  At this stage the allocator has yet to change cache attributes or account
  for the allocation. Normal release of a completed allocation is unchanged.
- [#1663](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1663)
  by a-pushkin clears transient layer synchronization state on duplication
  and tracks display semaphore reservations through commit or cancellation.
  This fork also prepares all affected CRTCs before swapping DRM state.
  If fence conversion fails, the driver cancels reservations and calls
  `drm_atomic_helper_unprepare_planes`. Check that the target kernel exports
  this helper. See 0124 above for event handling after the state swap.

The DMA-BUF size changes affect internal function signatures. Rebuild RM,
NVKMS and the kernel modules together. Mixing old and new objects can pass
a size through incompatible argument types.

## Memory diagnostics

Revision 12 extends the eight RM warning sites introduced in revision 10
to twelve. Add `-DNV_RM_PRESSURE_TRACE=1` to `EXTRA_CFLAGS` for RM.
Pass `NV_KMS_PRESSURE_TRACE=1` to make for NVKMS and DRM diagnostics.
Use a clean build for each configuration: tracing changes an internal
DMA structure and adds a modeset helper. Release builds normally suppress
`LEVEL_WARNING` in `nvDbg_PrintMsg`; the compile flag alone does not
enable journal output. Use targeted `RmMsg` rules for the relevant sites.
Keep output private: it may include addresses, handles and process IDs.

Revision 12 reports at most 32 events per RM counter, with separate counters for
unmap miss categories and selected PMA requests. Filtering happens after the
counter advances. `freeBytes` samples total free memory before rollback;
it cannot establish the largest available contiguous allocation.
`sameMapperHit` tests the requested start address in one mapper's DMA
tree. It cannot establish ownership of a conflicting GVAS entry.
Direct FBMEM mappings omit origin metadata in revision 12. A zero serial
or length is inconclusive, and `rs=3` can include an exact match.
`waits` counts calls to the scrubber, including an empty queue.
NVKMS and DRM limit reports to 128 per stage or fallback category.
`allocated=1` records fallback allocation before GEM handle creation.
Thread IDs can help correlate events but do not identify transactions.
Messages from concurrent requests may interleave.

## Experimental changes since 620.85.02-8

- [#1733](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1733):
  adapt detached DMA nodes to the existing retention and alignment checks.
- [#1735](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1735):
  NVOS46 read-only access and NVOS47 deferred invalidation share bit 0.
  Leave RM unmap flags zero during automatic cleanup and failed-map rollback.
  Explicit NVOS47 requests and standalone ResServ keep their flags.
- `5e6e576e`: count discarded Xids when scheduling deferred reporting fails.

## Experimental changes since 620.85.02-7

| NVIDIA PR | Author | Integration and follow-up |
| --- | --- | --- |
| [#1711](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1711) | Gavinbombay | Release the reserved descriptor when sync file creation returns NULL. |
| [#1557](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1557) | Nirusaki-Malaal | Unwind only acquired NVKMS resources on early allocation failure. Includes the original host tests. |
| [#1647](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1647) | Zwannfrederick | Handle PCIe error recovery and release the ISR lock on device loss. `d000d8c7` scopes the deferred work flag to the two device unlock paths. |
| [#1578](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1578) | zichul | Defer eligible OOB Xid reports during atomic or recursive polling. `8677d9eb` hands off pending work after eight RPCs. The limit bounds RPC count per pass, not elapsed time. |
| [#1597](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1597) | diogochaves | Allow semaphore surface fences to detach on supported kernels. `996c0ed9` keeps PRIME's 96 ms cap for otherwise unlimited waits, pins the module for custom release callbacks and uses `dma_fence_free()` for RCU cleanup. |

These are experimental integrations. Normal module removal may remain
blocked as long as another client retains a pinned fence. Avoid forced
unload. Queue saturation and failed submissions can discard diagnostic
messages. The base release's rollback limitations still apply.

## Base series

The signed `620.85.02-7` tag starts from NVIDIA commit `f6913565e860`.
Each linked PR belongs to its original authors. The integration commits
record the upstream head hashes so reviewers can identify the exact
revisions even if a PR changes. Some follow-ups and tests were developed
with AI assistance.

## Upstream work and adaptations

| NVIDIA PR | Author | What changes here |
| --- | --- | --- |
| [#1354](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1354) | jonit-dev | Release untracked virtual address space when an unmap reaches another mapping owner's entry. |
| [#1398](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1398) | SammyTourani | Free the GSP channel group if construction fails after firmware allocated it. |
| [#1403](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1403) | SammyTourani | Keep a kernel client's user BAR1 mapping in a single range. |
| [#1498](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1498) | xa9igor | Restore the GPU-lock RMAPI interface during graphics channel cleanup. Follow-up `2d34bc1c` checks lock acquisition separately so an earlier error survives. |
| [#1525](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1525) | Lanxiao12345 | Allow a vmalloc fallback for DRM atomic state when contiguous allocation fails. |
| [#1542](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1542) | brunofgmag | Keep an existing device table entry on DMA insertion failure. `73ad5972` also frees the unlinked node if the first insertion fails. |
| [#1592](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1592) | nikita-voronoy | Account for layout constraints when automatically enabling static BAR1 with a power-of-two resizable BAR. |
| [#1653](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1653) | xander1421 | **Partial** (`82ce3ea0`): check reserved VA, nonempty intervals, containment and overflow for explicit local partial unmaps. Retain #1705's handling of sub-page requests. |
| [#1705](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1705) | yzhelezko | Round eligible partial unmaps outward to mapping pages, staying within the mapping. |
| [#1706](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1706) | yzhelezko | Normalize eligible shifted full unmaps. The integration shares two helpers with #1705. |
| [#1723](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1723) | HypoxanthineOvO | Reset the GSP timeout count after a successful reply. `ebf39422` preserves it when a condition callback completes the wait. |

## What happens when an unmap fails?

The resource server (ResServ), the DMA mapping tree and the GPU virtual
address space (GVAS) each track the mapping. Removing the middle of a
mapping leaves two ranges. If allocating either record fails after the
original has been deleted, restoring only the ResServ entry leaves the
layers disagreeing about which addresses are mapped.

1. **Agree on the interval** (`7bacb2ce`). ResServ aligns the range before
   splitting. If RM would change it again, it rejects the operation. An
   explicit unmap can signal that it retained the original record, including
   when the caller supplied a size of zero. Shift normalization is limited
   to eligible system-memory mappings with 4 KiB descriptor and mapping
   pages, a 64 KiB big page and a shift in `[4 KiB, 64 KiB)`.
2. **Stage the remaining ranges**. For eligible explicit local NV50 unmaps,
   prepare detached nodes and keep the original mapping visible through
   `dmaFreeMap`. Publish the remainders only after success, preserving
   the device table entry during replacement.
3. **Report early failures** (`356f0e35`). The GM107 DMA path uses
   `gvaspaceUnmapChecked`. Acquire the walk context before changing the
   tree and propagate lookup, context and removal failures. Existing callers
   can still use the void wrapper.

## Review boundaries

- The replacement still assumes exclusive access during tree updates.
  Reentrant readers need separate review. Teardown, kernel and peer paths
  have different lifetime rules.
- A failed TLB invalidation after a successful walk can leave GVAS changed
  while DMA and ResServ restore the original records. Restoring those
  records cannot restore page tables. The MMU walk still uses assertions
  for some internal errors.
- Generated NVOC headers are part of the published source. Integrating
  these changes into a tree that regenerates them requires corresponding
  updates to its generator inputs.

To inspect the integrated driver delta from a checkout with both refs:

```sh
git log --reverse --oneline f6913565e860..620.85.02-7
git diff f6913565e860 620.85.02-7 -- src kernel-open
```
