# Changelog

## 620.85.02-12 (experimental)

- Extend opt-in diagnostics for DMA mapping conflicts, ResServ unmap
  failures, PMA searches and display memory allocation failures.
- Keep allocation, eviction, unmap and display fallback policies unchanged.
- Direct framebuffer mappings lack origin metadata in this revision.
  See [diagnostic limitations](PATCHES.md#memory-diagnostics).

## 620.85.02-11

- Release acquired system page groups directly if allocation fails before
  accounting and page attribute changes.
- Integrate display semaphore handling from #1663. Prepare input fences for
  all affected CRTCs before swapping state or queuing flip events.
- Errors after the state swap can still leave flip events pending.

## 620.85.02-10

- Add opt-in warnings for failed contiguous reservations, channel group
  reservations, mapping conflicts, unmap lookup misses and invalidation errors.
  Allocation and mapping policies are unchanged.

## 620.85.02-9

- Prepare detached DMA remainder nodes before explicit local unmaps.
- Keep map access flags out of implicit RM unmap requests.
- Report the number of queued Xids discarded on work submission failure.
- Extend DMA, ResServ, PCIe recovery and fence lifetime tests.
- Late TLB failure handling remains unchanged.

## 620.85.02-8

- Added [five upstream changes](PATCHES.md#experimental-changes-since-6208502-7)
  for sync files, NVKMS cleanup, PCIe recovery, GSP reporting and DMA fences.
- Limited GSP batch size and the scope of deferred work suppression.
- Preserved PRIME wait semantics with a module lifetime reference.
- Added host regression coverage for all five integrations. Hardware
  recovery, interrupt timing and driver unload remain unverified.

## 620.85.02-7

First published integration, based on the NVIDIA 620.85.02 source release.
The signed tag points to `a9554788`. The module version remains `620.85.02`.

- Integrated work from [11 upstream PRs](PATCHES.md#upstream-work-and-adaptations),
  including selected checks from #1653.
- Added handling for GPU lock reacquisition failure, unlinked DMA nodes
  and callback completion during GSP waits.
- Staged DMA split records before unmapping and propagated early GVAS
  failures to the DMA caller.
- Added [five host regression scripts](TESTING.md) for GCC and Clang.

**Known limitation:** rollback after a late TLB invalidation failure
remains unresolved. See [review boundaries](PATCHES.md#review-boundaries).
