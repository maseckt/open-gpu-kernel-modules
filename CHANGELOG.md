# Changelog

## 620.85.02-8 (experimental)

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
