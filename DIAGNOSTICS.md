# 620.85.02 pressure diagnostics

Development continues on `diagnostics-620`. The `kakra-620-archive` tag
preserves the former branch tip at `26dadcbc`. Both lines share the base
at `68e737e2`; `58d36a5f` carries the host allocation changes from
`26dadcbc` into this branch. See [PATCHES.md](PATCHES.md)
for the original authors, kakra export numbers and local adaptations. The
additional reporting and scrub changes on this branch are downstream work.
Host tests use extracted code and simulated hardware. GPU validation is pending.

Use a clean rebuild with consistent flags across translation units.
`NV_RM_PRESSURE_TRACE=1` enables RM reports and changes internal scrub
signatures. `NV_VA_HISTORY=1` enables the optional `nvidia:nvidia_va`
tracepoint in kernel-open. Both are off by default. Keep captures private:
they include process and thread IDs, handles and GPU virtual addresses.

## Release RM warning filters

On this branch `NV_RM_PRESSURE_TRACE` is a C macro. Include
`-DNV_RM_PRESSURE_TRACE=1` in the RM compiler flags (for example via
`EXTRA_CFLAGS`). The Release message filter can still suppress warnings.
Generate the `NVreg_RmMsg` **value** from the exact patched source tree
with the C compiler used for RM:

```sh
python3 tools/rmmsg.py --cc gcc
python3 tools/rmmsg.py --cc clang --group all
```

The default selects four PMA reports: contiguous reserve, search, retry
and eviction. `--group all` selects all 19 pressure warning sites, including
VA, DMA, RS and context reports. Pick one invocation matching your compiler
and desired scope. The tool only preprocesses sources and prints a value.
It uses the common RM flags from this tree. Regenerate after source or
compiler changes: GCC and Clang can report different lines for the same
multiline `NV_PRINTF`. A missing message alone cannot establish that the
path was skipped. Per-site limits and log collection still matter.

## Host memory experiments

The allocation changes from `26dadcbc` apply even with tracing
disabled. The following **load-time parameters default to zero**. They
control host RAM. None changes the VRAM budget.

| Parameter | Effect when enabled |
| --- | --- |
| `defer_uncached_free` | Queue eligible last-reference releases on a worker. |
| `uncached_pool_max_mb` | Set a shared MiB cap for supported uncached and write-combined pools. |
| `sysmem_blocks` | Try whole pageblocks before single pages for eligible order-0 requests. |
| `sysmem_idle_trim` | Periodically return clean pages from idle pools above a per-pool floor. |
| `sysmem_block_reserve_mb` | With `sysmem_blocks`, request a background buddy reserve on supported single-node systems. Refill can trigger reclaim and compaction. |

Keep these off on production systems. Host tests use extracted functions
with injected failures and simulated scheduling. Hardware validation,
cache attribute failures, concurrent shrinker activity and module unload
remain open. In particular, flushing the deferred free worker alone does
not demonstrate completion of the separate memory accounting work.

With `NV_PRESSURE_COUNTERS=1`, `/proc/driver/nvidia/sysmem` reports
outstanding requested OS pages by caching type, reserve size and target,
and pooled OS pages by node and order. The samples can span updates.
`vram_pressure` also reports host bytes: `sysmem_block` includes
`sysmem_block_reserve`; `sysmem_block_tail` separates an unserved single
pageblock tail when the reserve is active. `sysmem_block_fallback` records
remaining demand before single-page allocation. These values can include
requests that later fail. `page_pool_trim` counts bytes returned by idle
trimming.

## GEM allocation reports

Use `NV_KMS_PRESSURE_TRACE=1` consistently across DRM translation units.
After an initial allocation failure the report includes the numeric DRM
file ID, `requested` and `returned` compressibility, and final ioctl `rc`.
`frees` samples device-wide GEM destructor calls to `freeMemory` before
the first attempt. It cannot confirm VRAM reclamation. `returned` alone
cannot establish installed compression. Reports are capped at 128 per
fallback category. Existing OFFSCREEN fallback and errno are preserved.

## Experimental scrub changes

The scrub changes also apply with tracing disabled. A completion confirmed
on the timeout recheck must transfer the completed entries. A submission
failure stops the batch and returns its error while the caller consumes
prior completions. The host tests cover ring wrap, partial submissions,
two batches and five PMA call sites. They model rejection before hardware
acceptance. Asynchronous failures after acceptance, concurrent scrubber
invalidation and NUMA teardown still need hardware testing.

After successful page eviction, NUMA now treats scrub submission or wait
OOM as a cleanup error. Retrying another region would lose track of pages
already obtained. Host tests cover this decision only. Whether cleanup
holds those pages until all accepted GPU work finishes remains unverified.

## Reading reports

- `PMA contiguous reserve` samples the top pool before rollback. `poolFree`
  counts whole free chunks and `poolPartial` counts partially used chunks.
  For `poolReserve`, `requested` is the shortfall after subtracting whole
  free chunks. `completed` counts successful upstream allocations in this
  attempt. These counters do not measure contiguous free VRAM.
- Pair `PMA search`, `PMA retry` and `PMA eviction` by module lifetime, bucket, report and
  thread. The two buckets each report at most 32 failures. `waits` counts
  calls, `empty` empty queues, `loops` polling iterations, `late` completions
  confirmed on timeout recheck. `scrubItems` counts entries reported on
  success; `copied` counts transferred entries. Neither measures pages.
- `blocked` and `evictBlocked` accumulate the bitmap indices encountered at
  blocked candidates during normal and eviction searches. Bits 0–6 correspond
  to unpinned, pinned, evicting, scrubbing, persistent, NUMA reuse and
  blacklist. Skipped maps and nested localization probes are excluded.
  These masks cannot establish the largest eligible contiguous range.
- For failed non-NUMA contiguous searches, `requestOff` records DONT_EVICT;
  `retryOff` records the retry after the scrub wait, which disables eviction
  even on an empty queue. `predictExit`, `selectorEnd` and `badRange` mark
  early exits (OOM prediction, region-list sentinel and inverted offsets).
  `denied` counts failed free searches that skipped the eviction loop.
  `noLocal` counts scans with no localizable frames for a localized request.
- `evictScans` counts scans with permission. `searches` counts entries into
  the evictable search, `misses` counts those returning no range. `span`
  and `alignMiss` count insufficient clipped spans and sufficient spans
  with no aligned start, respectively. `localSkip` records any observed
  localization exclusion in that search. Conditions may overlap across
  regions. Only when `searches` is nonzero, `firstReg`, inclusive `lo`/`hi`
  and alignment residue `pad` describe the first such search in 64 KiB
  frames relative to its region. Other counts cover the entire request.
- `cbSeen` records range callback registration under the PMA lock for
  permitted scans (bit 0 absent, bit 1 present). Registration does not
  select candidates. `candidates` counts IN_USE results, `evicts` counts
  returned contiguous helper calls. Interpret `eviction` only if `evicts`
  is nonzero: the helper includes scrub handling. `otherScan` counts
  alternate scan implementations, `unexpected` counts permitted scans
  returning a status other than OK, NO_MEMORY or IN_USE. Do not infer
  callback success or ownership from a zero-initialized field.
- `VA remove miss` records a failed lookup of the first VA in the GVAS block.
  `DMA unwind` records cleanup after local DMA programming. `registered=0`
  means local registration failed; `registered=1` means a later step failed.
  `status` is the original error and `free` is the DMA cleanup result. `src`
  and `len` are the original request, before any peer translation or rounding.
  Each site reports the first 32 occurrences. A shared VAS and VA alone do
  not establish identity across address reuse, or prove hardware state.
- `DMA lineage` compares stored flag words when a previous mapping exists.
  `halFlags` includes local reuse forcing. `VA map rejected` describes
  decoded update inputs. A rejected request cannot establish the old
  mapping's permissions or the compression state of an installed entry.

## Offline analysis

Use one dedicated, unfiltered trace instance with only `nvidia:nvidia_va`.
Save per-CPU `cpuN/stats` in `before` after clearing the buffer and in
`after` after stopping tracing. Read `trace` without consuming it. Preserve
the normal CPU column. Use one matching kernel journal interval and one
module lifetime. From the repository root:

```sh
python3 tools/va/capture.py before after < capture.txt
python3 tools/va/history.py < capture.txt
python3 tools/va/join.py before after kernel.log < capture.txt
```

The checker rejects inconsistent CPU sets, counter losses, reader activity,
event count mismatches and sequence gaps. Operations outside the recording
window and internal RM operations remain invisible. The join requires an
exact range and a unique candidate. The two streams lack a shared operation
ID. Treat matches as evidence for investigation only.
