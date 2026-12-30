# 620.85.02 pressure diagnostics

Experimental branch based on `kakra-620` at `68e737e2`. See [PATCHES.md](PATCHES.md)
for the original authors, kakra export numbers and local adaptations. The
additional reporting and scrub changes on this branch are downstream work.
Host tests use extracted code and simulated hardware. GPU validation is pending.

Use a clean rebuild with consistent flags across translation units.
`NV_RM_PRESSURE_TRACE=1` enables RM reports and changes internal scrub
signatures. `NV_VA_HISTORY=1` enables the optional `nvidia:nvidia_va`
tracepoint in kernel-open. Both are off by default. Keep captures private:
they include process and thread IDs, handles and GPU virtual addresses.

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

- Pair `PMA search` and `PMA retry` by module lifetime, bucket, report and
  thread. The two buckets each report at most 32 failures. `waits` counts
  calls, `empty` empty queues, `loops` polling iterations, `late` completions
  confirmed on timeout recheck. `scrubItems` counts entries reported on
  success; `copied` counts transferred entries. Neither measures pages.
- `blocked` and `evictBlocked` accumulate the bitmap indices encountered at
  blocked candidates during normal and eviction searches. Bits 0–6 correspond
  to unpinned, pinned, evicting, scrubbing, persistent, NUMA reuse and
  blacklist. Skipped maps and nested localization probes are excluded.
  These masks cannot establish the largest eligible contiguous range.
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
