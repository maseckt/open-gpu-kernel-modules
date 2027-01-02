# Patch guide

[Overview](README.md) · [Test coverage](TESTING.md) · [Release history](CHANGELOG.md) · [Diagnostics](DIAGNOSTICS.md)

The source already contains the changes below. The tables identify each
upstream contribution and explain where this fork differs. Numbers with
leading zeros refer to kakra's export. Links marked `#` refer to NVIDIA
pull requests or issues.

## Development since revision 12

The build checks whether the target kernel provides `WQ_PERCPU`. When it
does, the driver sets that flag on `nv_account_mm`. Kernels without the
flag keep the existing workqueue setup.

### GPU loss and device release

- PM-yanmao's [#1688](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1688)
  limits interrupt and semaphore polling after GPU loss. This adaptation
  checks device state before each scrub wait read and keeps the trace
  counters. On loss or reset, the locked scrub check uses the last observed
  completion within the submitted range. Hardware teardown remains unverified.
- PM-yanmao's [#1690](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1690)
  defers `nv_dev` cleanup until DRM device release. This fork frees
  `display_events` at the same time and counts GEM `freeMemory` calls
  only when they run. Kernels without `drm_dev_enter` lack its unplug
  synchronization. Delayed close during hot unplug still needs hardware tests.

### DisplayPort and FlipLock

- Kevin Lewis, [#1759](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1759),
  `a2929a97`. An interrupted attach can leave a device in a group before
  the group becomes active. Cleanup removes the device from active and
  inactive groups and from DSC and VBIOS tracking before deletion. The
  driver also rejects duplicate membership and clears destroyed group
  pointers during pause and resume. See [issue 1568](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1568).
- moyinzunza, [#1714](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1714),
  `23780361`. Removing a lock group clears `flipLock` and `flipLockPin`
  in `headControl`, where the enable path sets them. The driver respects
  frame lock ownership masks and schedules one synchronous kickoff per
  affected display device.

### VAS lookup failure during unmap

For an explicit size-zero request, the resource server, ResServ, looks up
the exact start address and passes the full interval to RM. If the VAS
lookup fails before unmap begins, RM can tell ResServ to restore the entry.
The caller still receives the lookup error.

This path requires reserved VA, a local DMA record at the same address
and a memory descriptor whose size matches the interval. Automatic teardown,
RPC allocations, indirect peers, P2P and kernel mappings keep their previous
behavior. The [regression test](tests/rm/test-vas-retention.py) exercises
these conditions.

## What happens when an unmap fails?

ResServ, the DMA tree and the GPU virtual address space each track a
mapping. Removing the middle leaves two ranges. If a remainder allocation
fails after removal, restoring only the ResServ entry leaves the three
records inconsistent. The explicit local path orders the work as follows:

1. ResServ aligns the interval before splitting it. RM rejects a second
   change to that interval. Commit `7bacb2ce` lets explicit requests signal
   retention even for size zero. Shift normalization requires system memory,
   4 KiB descriptor and mapping pages, a 64 KiB big page and a shift in
   `[4 KiB, 64 KiB)`.
2. For eligible NV50 requests, RM prepares detached remainder nodes and
   keeps the original mapping visible through `dmaFreeMap`. It publishes
   the remainders only on success and keeps the device table entry in place.
3. Commit `356f0e35` switched the GM107 DMA path to `gvaspaceUnmapChecked`. It
   acquires the walk context before changing the tree and returns lookup,
   context and removal errors. Other callers can still use the void wrapper.

## Review boundaries

- The GVAS teardown loop can retry a
  failed unmap indefinitely. See [issue 1747](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1747)
  for the teardown problem.
- Tree replacement assumes exclusive access. Reentrant readers need separate
  review. Teardown, kernel and peer paths have different lifetime rules.
- If TLB invalidation fails after a successful walk, GVAS can change while
  DMA and ResServ restore the original records. Restoring records cannot
  restore page tables. The MMU walk still asserts on some internal errors.
- This source includes generated NVOC headers. Trees that regenerate them
  need matching changes to the generator inputs.

## Selected fixes from kakra's 620.85.02 series

The integration starts at revision 12, `b4276114`. The [pinned export by kakra](https://github.com/kakra/ogkm-experimental/tree/c507de9952313bd4a9220337251f4d6b431beb0b/patches/620.85.02)
corresponds to this [driver snapshot](https://github.com/kakra/open-gpu-kernel-modules/tree/4d60f3cbe707e5862213ffe4af8466c44d7c01d6).
The export credits [gulafaran/patches](https://github.com/gulafaran/open-gpu-kernel-modules/tree/patches)
as the source or intermediate series. The tables follow the patch headers.
The patches in the first table also credit Claude Opus 5.5 as co-author.

| Export | Author | Change and local differences |
| --- | --- | --- |
| 0032 | Tom Englund | The GEM destructor saves the import owner's module before dropping the import reference. It releases the module after GEM cleanup. |
| 0035 | Tom Englund | A failed static BAR1 reference request leaves the caller's range intact. |
| 0036 | Tom Englund | The driver creates physical maps on demand and removes empty maps on error or final unmap. |
| 0046 | Tom Englund | PRIME returns error pointers for invalid sizes and allocation failures. This fork also rejects zero before calculating the inclusive limit. |
| 0047 | Tom Englund | The wait path returns setup errors, replaces binary syncobj fences and releases unused timeline chains. This fork returns `-ENOMEM` if wait allocation fails. |
| 0055 (partial) | Tom Englund | Plane duplication and destruction balance `FMT_CTM` blob references. With an active plane pipeline, the existing CRTC color property rules still apply. |
| 0079 (partial) | Tom Englund | MemoryMapper checks worker allocation. This fork checks lock creation and releases the lock on dependency failure. Worker and waiter lifetime changes and VeilSilence's 0138 atomic annotation remain outside this series. |
| 0081 | Tom Englund | CE releases its completion event before ending channel transfers. Cleanup requires enabled callbacks and successful event setup because a HAL stub can succeed without registering an event. |
| 0090 | Tom Englund, [NVIDIA issue #1418](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1418) | Registration saves the engine list while holding its insertion lock. Unregister drains active notifications on the same list. |
| 0100 | lain, [NVIDIA #1426](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1426) | The result starts empty. The caller acquires the reuse reference after range allocation. Both call sites retain their error reporting. |
| 0111 | Tom Englund | The VRR cursor unstall timer releases its reference after it fires. |
| 0112 | Tom Englund | After a post-flip IMP or GPU/CPU time refresh timer fires, the driver releases it before clearing or replacing the handle. |
| 0124 | Tom Englund | DRM reclaims queued flips if NVKMS rejects the apply after state swap. A syncpt copy failure leaves accepted hardware flips intact. This fork keeps semaphore preflight, queues hardware and deferred events in FIFO order and tracks vblank acquisition per flip. |
| 0132 | Tom Englund | The DMA path limits address writes to the requested page count and rejects short mappings. This fork also requires full physical and DMA address coverage at initial SGT registration. |
| 0133 | Tom Englund | KAPI and RM preserve 64-bit DMA-BUF sizes and inclusive limits. They reject zero aligned sizes and page counts above the 32-bit limit for a single imported submap. |
| 0146 | VeilSilence, co-author Tom Englund | One DRM worker handles display changes, MST creation and content protection. Teardown drains it before both delayed consumers. At dequeue, this fork saves the HDCP topology in KAPI device storage and copies it to the pending display slot. The ioctl and public KAPI layout stay unchanged. |
| 0158 | Tom Englund, based on DejfCold's idea in [NVIDIA #1547](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1547) | The destructor walks parent descriptors iteratively. It frees each owned child before dropping the parent reference. Standby destruction can still recurse. |
| 0159 | Tom Englund | A failed registration preserves another waiter's semaphore auto-update. |
| 0161 | Tom Englund | Teardown clears the NISO surface it releases even if it frees the semaphore before the notifier. |
| 0176 | Tom Englund, [NVIDIA #1678](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1678) | The CE fault method buffer query returns its size lookup status to the caller. |
| 0180 | Tom Englund, [NVIDIA #1661](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1661) | If the default LUT is missing and no client LUT is enabled, the driver disables the output LUT and OCSC0. |
| 0181 | Tom Englund, [NVIDIA #1662](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1662) | Without the default LUT, teardown skips console restoration but still unregisters the console surface. |
| 0182 | Tom Englund, [NVIDIA #1648](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1648) | An idle request fails if the main layer is missing. |
| 0183 | Tom Englund, [NVIDIA #1632](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1632) | The IRQ path normalizes the mask before converting it to `NvBool`, regardless of the bit position. |
| 0184 | Tom Englund, [NVIDIA issue #1668](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1668) | Modeset returns lock errors. Duplicate or refused grants set `-EINVAL` because successful lock acquisition clears the initial error. |

These changes leave VRAM reserves, allocation backoff, mapping recovery
policy and scanout fallback unchanged.

### Host allocation changes

The following changes from the same export affect system RAM even when
tracing is off. Rebuild RM and the kernel interfaces together because
`nv_alloc_pages` takes a new `fail_fast` argument. DMA-BUF size changes
also require a matching NVKMS build. Old objects can pass an incompatible
size argument.

| Export | Author | Scope |
| --- | --- | --- |
| 0007 | Jialin Wang, [NVIDIA #1383](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1383) | Allocation tables at or above `PMD_SIZE` use `nv_vmalloc` and `nv_vfree` as a pair. |
| 0072, 0073 (partial) | Kai Krakow, co-author Claude Opus 5.5 | Only discontiguous high-order allocations with a smaller-page retry use `__GFP_NORETRY`. Scanout carveouts and the MMU path keep their existing behavior. |
| 0077, 0078 | Kai Krakow, co-author Claude Opus 5.5 | Intermediate kmalloc attempts avoid direct reclaim when vmalloc can handle the fallback. `os_alloc_mem` returns zeroed storage. |

`tests/kakra/alloc.py` and `tests/kakra/retry.py` use kernel substitutes
to check allocation routing, zeroing, cleanup and GFP flags. They cannot
measure allocation latency.

### Additional host memory experiments

The following adaptations share the same source. Their headers also credit
Claude Opus 5.5 as co-author. See [host memory settings](DIAGNOSTICS.md#host-memory-experiments)
for defaults, accounting and test limits.

| Export | Author | Local scope |
| --- | --- | --- |
| 0042–0043 | Tom Englund | Deferred frees and uncached pools have separate switches. If acquisition fails, the allocator restores the uncached prefix and returns acquired groups directly. |
| 0044 | Kai Krakow | The pool reserves capacity before allocating metadata. Signed page deltas use multiplication. |
| 0150 (partial) | Kai Krakow | GEM samples destructor activity. Local reports add file ID, compressibility and final status to evaluate 0071 and 0115 through 0118, including Tom Englund's 0118. The driver adds no backoff or compression retry. |
| 0199–0201 | Kai Krakow | The allocator supports optional block allocation and aligned cache type changes. It excludes carveout, aliased, coherent and compound requests from block splitting. System memory usage gauges require pressure counters. |
| 0202 | Kai Krakow | Idle trimming checks demand and budget before detaching the list and after sorting. It returns selected entries if the snapshot changed. |
| 0203, 0206 (partial) | Kai Krakow | The optional buddy reserve and single-block tails share the swap path across orders and preserve pending retry deadlines. The reserve never grows CMA. |

This fork omits 0204, 0205 and 0207. CMA and arena ownership need separate
rollback paths and a review of memory accounting.

## DMA lifecycle

The export credits veldenb via gulafaran for 0151 through 0153 and Kai
Krakow (kakra) for 0154 through 0156. The headers name Claude Fable 5.2 as
co-author on 0151 and Claude Opus 5.5 on 0152 through 0156.

- 0151 and 0152 preserve the error for a missing DMA record. ResServ already
  requests aligned bounds. A gap at the start cannot identify a neighboring
  record as the requested remainder.
- 0153 compares the original resource reference with the reference resolved
  for unmap when both exist. A mismatch emits a warning without changing
  the mapping. The token stays internal and address reuse can hide a change.
  RM saves origin offset and length before BAR1 translation, including for
  direct FBMEM. Both fragments and the temporary unmap record inherit them.
- 0154 counts constructed virtual memory objects with a nonempty DMA tree
  at destruction. It neither walks the tree nor forces unmap. The count
  gives no estimate of individual entries or leaked bytes.
- 0155 and 0156 distinguish missing DMA starts from ResServ lookup misses.
  They preserve errors and provide no per-object orphan estimate or separate
  procfs counter. A miss alone cannot identify its cause.

These diagnostics require `NV_RM_PRESSURE_TRACE=1`. Each of `DMA unmap miss`,
`DMA owner mismatch` and `DMA residual` prints the first 32 occurrences and
then powers of two. The 32-bit counters can wrap. Regenerate the `RmMsg`
filters for this checkout because revision 12 used different source lines.

## Optional pressure and fix counters

Kai Krakow (kakra) authored 0149, 0169 and 0195. All three headers credit
Claude Opus 5.5 as co-author. For a clean build, pass `NV_PRESSURE_COUNTERS=1`
to make for both RM and the kernel interfaces. Counters default to off and
work independently of tracing.

With procfs available, read `/proc/driver/nvidia/vram_pressure` and
`/proc/driver/nvidia/fix_hits` under the driver's usual permissions. Each
read-only row gives the event name, module-wide count, cumulative bytes
and monotonic timestamp in nanoseconds. Compare samples within one load.
Concurrent updates can span reads or publish timestamps out of order.
Several stages can count the same bytes. These totals cannot tell you
how much VRAM is free.

- 0149 separates `vidmem_no_memory` and `vidmem_hard_limit`, including early
  accounting failures. These statuses cannot establish physical exhaustion.
  Counters record smaller-page attempts after the retry checks and one final
  constructor result per retried request. DMA ioctl errors, client lookup
  misses and destruction with remaining DMA entries can overlap.
- GEM counters track video-to-system fallback attempts and allocation
  outcomes. `gem_sysmem_handle_ok` also requires GEM initialization and
  handle creation. System-to-system retries do not count as fallback.
  `gem_alloc_fail` includes final KAPI failures for scanout. The counters
  leave compression, backoff and placement unchanged.
- 0169 records `semsurf_waiter_kept` when cleanup preserves an update-only
  node. This fork omits counters for recovery paths it does not implement.
- 0195 records accepted offset corrections in `shifted_unmap`. The `_ok`
  and `_fail` suffixes give the ResServ result. This fork omits the broader
  eligibility rules from 0194. A successful return cannot verify hardware state.

## Memory diagnostics

Revision 10 introduced eight RM warning sites. Revision 12 raised the count
to twelve. Use the [current filter instructions](DIAGNOSTICS.md#release-rm-warning-filters)
for this checkout. Captures can expose addresses, handles and process IDs.

When reading older revision 12 logs, allow for these limits:

- Each RM counter prints up to 32 events. Unmap miss categories and selected
  PMA requests use separate counters. Filtering follows the increment.
  NVKMS and DRM print up to 128 reports per stage or fallback category.
- `freeBytes` samples total free memory before rollback. It says nothing
  about the largest contiguous range. `waits` includes empty scrub queues.
- `sameMapperHit` checks a start address in one mapper's DMA tree. It cannot
  establish GVAS ownership. Direct FBMEM lacks origin metadata in revision
  12. A zero serial or length is inconclusive. `rs=3` can include an exact match.
- `allocated=1` precedes GEM handle creation. Threads can interleave reports.
  A thread ID alone cannot identify a transaction.

## Revision 11

- In [#1278](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1278),
  plopresti describes partial system memory allocation failures. Following
  [Zwannfrederick's suggestion](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1278#issuecomment-7522201554),
  this fork returns acquired groups directly, including groups from the pool.
  At this point the allocator has changed neither cache attributes nor
  accounting. Completed allocations follow the normal release path.
- In [#1663](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1663),
  a-pushkin clears transient layer synchronization state on duplication and
  tracks display semaphore reservations until commit or cancellation. This
  fork prepares all affected CRTCs before the DRM state swap. On fence
  conversion failure it cancels reservations and calls
  `drm_atomic_helper_unprepare_planes`. The target kernel must export that
  helper. Patch 0124 covers events after the swap.

<a id="experimental-changes-since-6208502-8"></a>

## Revision 9

- [#1733](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1733)
  uses detached DMA nodes with this fork's retention and alignment checks.
- [#1735](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1735)
  separates NVOS46 read-only access from NVOS47 deferred invalidation.
  Both use bit 0. Automatic cleanup and failed-map rollback pass zero RM
  unmap flags. Explicit NVOS47 and standalone ResServ keep their flags.
- Commit `5e6e576e` counts discarded Xids when deferred reporting cannot start.

<a id="experimental-changes-since-6208502-7"></a>

## Revision 8

| NVIDIA PR | Author | Integration and follow-up |
| --- | --- | --- |
| [#1711](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1711) | Gavinbombay | The driver releases the reserved descriptor if sync file creation returns NULL. |
| [#1557](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1557) | Nirusaki-Malaal | Early allocation errors release only acquired NVKMS resources. The original host tests accompany the change. |
| [#1647](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1647) | Zwannfrederick | PCIe recovery releases the ISR lock on device loss. Commit `d000d8c7` limits the deferred work flag to two device unlock paths. |
| [#1578](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1578) | zichul | Atomic or recursive polling defers eligible OOB Xids. Commit `8677d9eb` hands off pending work after eight RPCs per pass. Elapsed time remains unbounded. |
| [#1597](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1597) | diogochaves | Supported kernels can detach semaphore surface fences. Commit `996c0ed9` keeps PRIME's 96 ms cap on otherwise unlimited waits, pins the module for custom release callbacks and uses `dma_fence_free()` for RCU cleanup. |

A client holding a pinned fence can block normal module removal. Avoid
forced unload. A full queue or a failed submission can discard reports.
The rollback limits described above still apply.

## Base series

The signed `620.85.02-7` tag starts from NVIDIA commit `f6913565e860`.
The integration commits record upstream head hashes so readers can find
the original revisions after a PR changes. Some follow-ups and tests were
developed with AI assistance.

## Upstream work and adaptations

| NVIDIA PR | Author | What changes here |
| --- | --- | --- |
| [#1354](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1354) | jonit-dev | Unmap releases untracked VA when it reaches an entry owned by another mapping. |
| [#1398](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1398) | SammyTourani | If construction fails after firmware allocates the GSP channel group, cleanup frees that group. |
| [#1403](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1403) | SammyTourani | A kernel client's user BAR1 mapping stays within one range. |
| [#1498](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1498) | xa9igor | Graphics channel cleanup restores the GPU-lock RMAPI interface. Commit `2d34bc1c` checks lock acquisition separately to preserve an earlier error. |
| [#1525](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1525) | Lanxiao12345 | DRM atomic state allocation can fall back to vmalloc if contiguous allocation fails. |
| [#1542](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1542) | brunofgmag | A failed DMA insertion preserves the existing device table entry. Commit `73ad5972` also frees the unlinked node on first insertion failure. |
| [#1592](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1592) | nikita-voronoy | Automatic static BAR1 selection checks layout constraints for a power-of-two resizable BAR. |
| [#1653](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1653) | xander1421 | This fork takes only the checks in `82ce3ea0` for reserved VA, nonempty intervals, containment and overflow on explicit local partial unmaps. Sub-page requests follow #1705. |
| [#1705](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1705) | yzhelezko | Eligible partial unmaps round outward to mapping pages within the original mapping. |
| [#1706](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1706) | yzhelezko | The driver normalizes eligible shifted full unmaps. This fork shares two helpers with #1705. |
| [#1723](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1723) | HypoxanthineOvO | A successful GSP reply resets the timeout count. Commit `ebf39422` preserves the count when a condition callback ends the wait. |

To inspect the first published integration, run these commands in a clone
with both references:

```sh
git log --reverse --oneline f6913565e860..620.85.02-7
git diff f6913565e860 620.85.02-7 -- src kernel-open
```
