# Changelog

Revision numbers identify changes in this fork. All entries use NVIDIA's
620.85.02 kernel module version, user-space driver and GSP firmware.

## Development since revision 12

- [#1759](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1759) removes
  references to lost DisplayPort devices even when an attach stopped early.
- [#1714](https://github.com/NVIDIA/open-gpu-kernel-modules/pull/1714) clears
  FlipLock state on affected heads when the driver removes a lock group.
- ResServ restores the original mapping when VAS lookup fails before an
  explicit size-zero unmap of an exact local DMA mapping. The lookup error
  reaches the caller. Automatic teardown follows the existing path.
- DMA rollback uses the mapped address. RM checks partial unmap bounds
  and PMA checks the range it can search for eviction candidates.
- The allocator unwinds incomplete pool setup. Scrub callers keep completed
  entries when a later submission fails. These changes apply with tracing off.
- DRM holds the PRIME owner's module reference through GEM cleanup and
  reclaims queued flips when NVKMS rejects a commit after the state swap.
- The kernel feature check selects `WQ_PERCPU` for `nv_account_mm` when
  available. Older kernels keep the previous queue flags.

[Host tests](TESTING.md) cover both display changes.
Hardware validation is pending. These changes do not address the GVAS
cleanup loop in [NVIDIA issue 1747](https://github.com/NVIDIA/open-gpu-kernel-modules/issues/1747)
or [late TLB failures](PATCHES.md#review-boundaries).

## 620.85.02-12

This experimental revision added optional reports for DMA conflicts,
ResServ lookup failures, PMA searches and display allocation failures.
It kept the existing allocation, eviction, unmap and display fallback rules.
Direct framebuffer mappings in this revision lack [origin metadata](PATCHES.md#memory-diagnostics).

## 620.85.02-11

- If system memory allocation fails before accounting or cache attribute
  changes, the allocator returns the page groups it has acquired.
- The display path incorporates #1663 and prepares input fences for all
  affected CRTCs before it swaps state or queues flip events. In this
  revision, errors after the swap can still leave events pending.

## 620.85.02-10

Optional warnings cover failed contiguous and channel group reservations,
mapping conflicts, unmap lookup misses and invalidation errors. The warnings
leave allocation and mapping decisions unchanged.

## 620.85.02-9

- RM prepares detached DMA remainder nodes before explicit local unmaps.
  Implicit unmaps no longer inherit map access flags.
- GSP reports how many queued Xids it discards when work submission fails.
- The host suites cover more DMA, ResServ, PCIe recovery and fence lifetime
  cases. Late TLB failure handling remains unchanged.

## 620.85.02-8

[Five upstream changes](PATCHES.md#revision-8) cover sync files, NVKMS
cleanup, PCIe recovery, GSP reports and DMA fences. Follow-up changes limit
GSP batch size, narrow the scope of deferred work suppression and hold a
module reference while preserving PRIME wait behavior. Host tests cover all
five changes. Hardware recovery, interrupt timing and unload remain unverified.

## 620.85.02-7

The first published integration has a signed tag at `a9554788`. It includes
[work from 11 upstream PRs](PATCHES.md#upstream-work-and-adaptations),
including selected checks from #1653.

- RM handles GPU lock reacquisition errors and releases unlinked DMA nodes.
- The DMA path prepares split records before unmap and returns early GVAS
  failures to the caller. [Late invalidation](PATCHES.md#review-boundaries)
  can still leave the mapping records inconsistent.
- GSP waits distinguish callback completion from a firmware reply.
- The first [five host scripts](TESTING.md) run with GCC and Clang.
