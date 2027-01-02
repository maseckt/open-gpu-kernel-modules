# Memory diagnostics for 620.85.02 development branches

Keep captures private. A trace can contain process and thread IDs, handles
and GPU virtual addresses. Collect data from one module load at a time.
Record the source revision, compiler and build flags with each capture.

## Choose what to record

All five switches default to off. Start with a clean build and use the
same settings across translation units. Tracing changes internal DMA
structures and scrub function signatures.

| Setting | Where to set it | What it records |
| --- | --- | --- |
| `-DNV_RM_PRESSURE_TRACE=1` | RM compiler flags, for example `EXTRA_CFLAGS` | RM warnings for PMA, VA, DMA, ResServ and context operations |
| `-DNV_PMA_REGION_TRACE=1` | RM compiler flags, with `NV_RM_PRESSURE_TRACE=1` | Complete physical 2 MiB groups in a failed PMA search range |
| `NV_KMS_PRESSURE_TRACE=1` | Make variable for NVKMS and DRM | Display allocation failures and GEM fallback results |
| `NV_PRESSURE_COUNTERS=1` | Make variable for RM and kernel interfaces | Module counters and system memory statistics in procfs |
| `-DNV_VA_HISTORY=1` | C compiler flags for `kernel-open` | The `nvidia:nvidia_va` tracepoint |

## Release RM warning filters

Release builds can suppress `LEVEL_WARNING` even when RM tracing is on.
Generate the `NVreg_RmMsg` value in the exact source tree used for the
build. Use the same compiler that built RM. For example, choose one of
these commands according to the compiler and reports you need:

```sh
python3 tools/rmmsg.py --cc gcc
python3 tools/rmmsg.py --cc clang --group all
python3 tools/rmmsg.py --cc clang --region
```

The default group selects five PMA reports for contiguous reservations,
searches, retries, eviction and bitmap samples. `--group all` selects
20 sites. Add `--region` to either group if you enabled the region trace.
It adds the `PMA range` site to the filter.
The script preprocesses the source with the common RM flags and prints
the value. It leaves the running system unchanged.

Regenerate the value after changing the compiler or source. GCC and Clang
can assign different line numbers to a multiline `NV_PRINTF`. A filter,
a reporting limit or an incomplete capture can hide an event.

## Reading reports

### PMA reservations and searches

`PMA contiguous reserve` samples the top pool before rollback. `poolFree`
counts whole free chunks. `poolPartial` counts chunks in use that still
have space. For `poolReserve`, `requested` gives the shortfall after the
allocator accounts for whole free chunks. `completed` counts successful
upstream allocations in this attempt. None of these fields gives the
largest contiguous range available in VRAM.

Match `PMA search`, `PMA retry` and `PMA eviction` within one module load
by bucket, report number and thread. Each of the two buckets prints at
most 32 failures. Counts cover the request unless a field says otherwise.

| Fields | Interpretation |
| --- | --- |
| `waits`, `empty`, `loops`, `late` | Scrub wait calls, empty queues, poll iterations and completions confirmed on the timeout recheck, respectively. |
| `scrubItems`, `copied` | Entries reported on success and entries transferred. One entry can cover several pages. |
| `blocked`, `evictBlocked` | Bitmap indices seen at blocked candidates during normal and eviction searches. Bits 0 through 6 represent unpinned, pinned, evicting, scrubbing, persistent, NUMA reuse and blacklist. The masks exclude skipped maps and nested localization probes. |
| `requestOff`, `retryOff` | For failed non-NUMA contiguous searches, the request set `DONT_EVICT` or the retry disabled eviction after a scrub wait. Even an empty queue can precede that retry. |
| `predictExit`, `selectorEnd`, `badRange` | The scan stopped at an OOM prediction, the end of the region list or inverted offsets. A prediction alone cannot establish physical exhaustion. |
| `denied`, `noLocal` | Failed free searches that skipped eviction, and localized scans that found no localizable frames. |
| `evictScans`, `searches`, `misses` | Scans with permission to evict, calls to the evictable search and calls that returned no range. |
| `span`, `alignMiss`, `localSkip` | The clipped span was too short, a sufficient span lacked an aligned start, or localization excluded a candidate. Conditions can overlap across regions. |
| `firstReg`, `lo`, `hi`, `pad` | Read these only when `searches` is nonzero. They describe the first search region, inclusive offsets and alignment residue in region-relative 64 KiB frames. |
| `cbSeen` | Callback registration under the PMA lock during permitted scans. Bit 0 records absence and bit 1 records presence. Registration alone selects no candidate. |
| `candidates`, `evicts`, `eviction` | `IN_USE` results, completed calls to the contiguous helper and its status. Read `eviction` only when `evicts` is nonzero. The helper also handles scrub work. |
| `otherScan`, `unexpected` | Alternate scan implementations and permitted scans that returned a status outside `OK`, `NO_MEMORY` and `IN_USE`. |

A zero-initialized field cannot confirm ownership or callback success.
The masks show which states the scan encountered. They cannot tell you
how large an eligible range was.

### VA and DMA

`VA remove miss` records a failed lookup of the first VA in a GVAS block.
`DMA unwind` records cleanup after local DMA programming. Each site prints
the first 32 occurrences. Read the unwind fields together:

- `registered=0` means local registration failed. `registered=1` places
  the failure after registration.
- `status` gives the original error. `free` gives the DMA cleanup result.
- `src` and `len` describe the request before peer translation or rounding.

`DMA lineage` compares stored flag words when a previous mapping exists.
`halFlags` includes local reuse forcing. `VA map rejected` describes the
inputs to the attempted update. Those inputs cannot tell you the permissions
or compression state of the installed mapping. Reuse of the same VAS and VA
can also hide a change of mapping. See the [DMA sampling rules](PATCHES.md#dma-lifecycle).

### PMA fragmentation

Decode one module load at a time. The counters restart on reload.

```sh
python3 tools/pma_join.py < kernel.log > reports.jsonl
```

The decoder groups the five search records by bucket and report number.
It checks the thread and first region when present. `missing` lists absent
records, including optional ones. `--keep-valid` skips malformed lines or
reports and writes warnings to stderr. Duplicate record types for a key
stop decoding in either mode. GEM reports lack this key, so the decoder
leaves them separate.

`PMA sample` shows up to 64 frames around the first eviction blocker.
Each character represents 64 KiB. Spaces fall outside the search.
`.` means free, `P` pinned, `u` unpinned, `E` evicting, `S` scrubbing,
`p` persistent, `N` NUMA reuse, `B` blacklisted and `+` multiple bits.
Offsets are relative to the region. The sample ends before `end_exclusive`.
The retry record includes both endpoints.

`PMA range` appears as `first_pass` in the decoded report. It counts
complete, physically aligned 2 MiB groups in the first eligible failed
search. `ready` counts free groups and `longest` gives the longest free
run in groups. `withEvict` ignores unpinned and persistent bits.
`ifScrubDone` ignores only scrubbing. Each projection has its own longest
run. Neither predicts completion or covers other regions.

The optional walk runs under the PMA lock for ranges up to 8 GiB. It
stops after the first localized allocation. All GPUs share four slots
per bucket. Each block of eight failure numbers allows one reservation.
A successful retry still consumes the slot. Concurrent failures can move
the final report into another block or past the limit of 32.

## GEM allocation reports

After the first allocation fails, the DRM report includes the numeric file
ID, `requested` and `returned` compressibility, and final ioctl `rc`.
`frees` samples device-wide GEM destructor calls to `freeMemory` before
the first attempt. It cannot confirm that VRAM became available.
`returned` alone cannot confirm compression. Each fallback category prints
up to 128 reports. Tracing preserves OFFSCREEN fallback and errno.

## Host memory experiments

These load-time parameters default to zero. They affect system RAM and
leave the VRAM budget unchanged. Keep them off on production systems.

| Parameter | Effect when enabled |
| --- | --- |
| `defer_uncached_free` | Queue eligible last-reference releases on a worker. |
| `uncached_pool_max_mb` | Set a shared MiB cap for supported uncached and write-combined pools. |
| `sysmem_blocks` | Try whole pageblocks before single pages for eligible order-0 requests. |
| `sysmem_idle_trim` | Periodically return clean pages from idle pools above a per-pool floor. |
| `sysmem_block_reserve_mb` | With `sysmem_blocks`, request a background buddy reserve on supported single-node systems. Refill can trigger reclaim and compaction. |

With `NV_PRESSURE_COUNTERS=1`, `/proc/driver/nvidia/sysmem` shows outstanding
requested OS pages by cache type, reserve size and target, and pooled OS
pages by node and order. The fields can span several updates.

The `vram_pressure` file also includes host bytes. `sysmem_block` already
includes `sysmem_block_reserve`. With the reserve active, `sysmem_block_tail`
tracks an unserved single pageblock tail. `sysmem_block_fallback` records
remaining demand before single-page allocation. These requests can still
fail. `page_pool_trim` counts bytes that idle trimming returned.

Host tests inject errors and simulate scheduling. Cache attribute failures,
concurrent shrinker activity and module unload still need hardware tests.
Flushing the deferred free worker does not prove that the separate memory
accounting work finished.

## Experimental scrub changes

The scrub changes apply even with tracing off. If the timeout recheck
confirms completion, the caller receives the completed entries. A submission
error stops the batch. The caller processes earlier completions and receives
the error. After successful page eviction, NUMA treats an OOM during scrub
submission or wait as a cleanup error. Trying another region at that point
would lose track of pages already obtained.

Host tests cover ring wrap, partial submissions, two batches, five PMA call
sites and the NUMA retry decision. They model rejection before hardware
accepts work. They cannot verify that cleanup holds the pages until all
accepted work finishes. Asynchronous failures, concurrent scrubber
invalidation and NUMA teardown still need hardware validation.

## Offline analysis

1. Use a dedicated trace instance with only `nvidia:nvidia_va` and no filters.
   Clear the buffer and save each `cpuN/stats` file under `before`.
2. Stop tracing and save the same files under `after`. Read `trace` without
   consuming it. Preserve the CPU column in `capture.txt`.
3. Save the matching kernel journal interval as `kernel.log`. Keep both
   streams within one module load. Run these commands from the repository root:

```sh
python3 tools/va/capture.py before after < capture.txt
python3 tools/va/history.py < capture.txt
python3 tools/va/join.py before after kernel.log < capture.txt
```

The checker rejects CPU set mismatches, counter losses, reader activity,
event count mismatches and sequence gaps. Internal RM operations and events
outside the capture window remain invisible. The join requires an exact
range and a unique candidate. The streams share no operation ID, so even
a unique match needs independent confirmation.

## Source history

Development continues on `diagnostics-620`. The `kakra-620-archive` tag
preserves `26dadcbc`. Both lines start at `68e737e2`. Commit `58d36a5f`
imports the host allocation changes from `26dadcbc`. The [patch guide](PATCHES.md)
lists the original authors and local changes. This fork adds the reporting
and scrub changes described above.
