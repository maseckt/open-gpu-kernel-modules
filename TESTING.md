# Host regression tests

Run `python3 tests/kakra/run.py` for the [selected kakra series changes](PATCHES.md#selected-fixes-from-kakras-6208502-series).
The runner compiles code extracted from the current checkout with GCC and
Clang under ASan and UBSan. It checks:

- Static BAR1 ownership and the complete reuse map/unmap routines with
  allocator faults, shared references, two contexts and untracked ranges.
- Display event dispatch for all 32 display bits, immediate flip delivery,
  repeat notifications during publication and topology snapshot lifetime.
  A pthread pauses publication before it queues hotplug and content protection
  work during teardown. The test substitutes DRM handlers and workqueue
  primitives. Real MST, HDCP, ownership transitions and unload need hardware
  validation. Repeated events for one display can coalesce.
- Plane matrix ownership, sub-ownership grant refusals and interrupted
  lock acquisition. The lock doubles model both the legacy mutex and
  the DRM helper that writes its result into the caller's status variable.
- Fired and canceled timers using the Linux dispatch and free routines,
  including failed refresh rescheduling. LUT tests inject allocation failure
  at each slot and exercise console teardown, bypass, HDR and client LUTs.
  The tests substitute hardware methods and do not exercise suspend/resume.
- DMA-BUF file descriptor and pointer imports, attachment and mapping
  failures, KAPI limits around 4 GiB, RM alignment for 4 and 64 KiB pages,
  and short, exact and excess scatterlist coverage. Sizes are synthetic;
  the harness does not allocate multi-gigabyte buffers or program an IOMMU.
- PRIME owner lifetime on final and shared GEM release, size validation,
  allocation failure and optional KAPI handles. Semaphore tests cover
  wait setup failures, queued and already signaled waits, binary replacement
  and timeline chain ownership with both allocation APIs.
- MemoryMapper constructor tail: success, worker allocation failure, lock
  creation failure and dependency failure after lock creation. The test
  checks resource ownership before any work is queued.
- DRM atomic check, commit and flip delivery on two heads. The harness
  injects apply rejection, late syncpt errors, failed vblank acquisition
  and completion before apply returns. It models one or two plane events
  and an older queued commit. These schedules assume rejected applies
  generate no further hardware events. They do not test real interrupts,
  partial hardware updates or display state recovery.
- CE completion teardown order, skipped registration and allocation/control
  failures. Engine tests cover missing or redirected notifier lookups,
  allocation failure, ordinary events and removal during simulated delivery.
  The host tests assume successful RM event release and live engine lists;
  they do not exercise hardware interrupts or failed client destruction.
- GEM allocation and handle failures, shifted unmap outcomes, accounting
  limits and sysmem retries. Four host threads issue 40,000 updates per
  compiler. Both proc readers run against a host seq_file substitute.
  These tests also check that the two counter headers match.
- Descriptor destruction depth and callback order for parent chains of 256
  and 16,384 nodes, shared parents, preallocated children and a standby buffer.
- DMA lookup error returns, unknown and differing resource references,
  residual tree reporting and sampling at 64 misses, with tracing on and off.
  `python3 tests/rm/test-split.py .` additionally checks the real DMA tree
  across a gap, address reuse and adjacent entries, and verifies lineage
  on temporary and surviving fragments under allocation and unmap failures.
- Semaphore registration on a selected node, including duplicate updates,
  duplicate handles and failed listener allocation.
- Repeated NISO teardown, cached and failed CE queries, missing and present
  display channels, and both IRQ macros with masks at two bit positions.

The containers, HAL, locks and kernel services are host substitutes. These
checks do not measure interrupt latency, allocator churn or GPU behavior.

On `experimental`, also run `python3 tests/experimental/run.py` from the
repository root. This runs the NVKMS tests and compiles extracted driver
code with GCC and Clang under ASan and UBSan. It checks descriptor cleanup,
PCIe error decisions, ISR lock release, fence references, timeouts and
deferred GSP reporting. The queue stress test uses four producers and one
worker. The delivered and explicitly dropped counts must sum to 40,000 per
compiler; their ratio depends on scheduling. Fence tests cover pending
lists, sequence wrap, external references and delayed release.

These tests model kernel services with host substitutes. They do not
exercise live PCIe recovery, concurrent device teardown, RCU grace periods
or module unloading.

Run these checks from the repository root on Linux. They need Python 3,
`gcc` and `clang` on `PATH`, plus the AddressSanitizer and UndefinedBehaviorSanitizer
runtimes. Both compilers must support C17. The tests
compile and execute C fragments from the checkout, so use a trusted tree
and an unprivileged account. No GPU or kernel headers are required.

```sh
set -eu
export UBSAN_OPTIONS=halt_on_error=1
for test in guards split flags vas unmap; do
    python3 "tests/rm/test-$test.py" .
done
python3 tests/rm/test-gsp.py src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c
```

Each script runs GCC and Clang. A nonzero exit indicates a failed check,
a compiler or runtime problem, or a mismatch between the source and the
fragment the test expects to extract.

| Script | Expected coverage per compiler |
| --- | --- |
| [guards](tests/rm/test-guards.py) | 16 channel cleanup and 13 range validation cases |
| [split](tests/rm/test-split.py) | 64 DMA cases, original mapping visibility, three alignment conflicts, registration failures and GVAS splits |
| [flags](tests/rm/test-flags.py) | Six automatic cleanups, six failed-map rollbacks and four explicit requests per ResServ configuration |
| [vas](tests/rm/test-vas.py) | 12 pre-walk cases and three simulated late TLB failures |
| [unmap](tests/rm/test-unmap.py) | Range alignment, shifted full unmaps, metadata copying and retention on failure |
| [gsp](tests/rm/test-gsp.py) | 36 combinations of timeout count, callback presence and poll result |

The `Known limitation: 3 TLB errors` line is expected. Those cases verify
that a late error can occur after the tree changes. They demonstrate the
[remaining rollback problem](PATCHES.md#review-boundaries).

The split and flag tests use ASan and UBSan.
The other tests use UBSan. GPU operations, firmware replies and locking are
simulated. A passing run cannot establish hardware recovery, concurrency
safety or performance.

## GitHub Actions

[RM checks](https://github.com/maseckt/open-gpu-kernel-modules/actions/workflows/rm.yml)
runs on pushes and pull requests targeting `patched-620.85.02` or
`experimental`. It replays the driver changes in a temporary Git index,
checks the syntax of changed RM C files and runs the six scripts above.
To repeat the first two checks locally, use a clone with full history:

```sh
python3 tests/rm/check-series.py
```

For a porting check, choose **Run workflow** and enter an NVIDIA tag
such as `620.85.02`. The extra step tries the same driver changes against
that tag without running code from it. A clean application only checks
patch context. Syntax and regression tests always use the selected fork
branch. The workflow never installs modules or publishes packages.

## Reporting a regression

Include the commit ID, failing command, compiler versions and the smallest
relevant output. Remove personal paths, device identifiers and credentials
before posting. Use [private reporting](SECURITY.md) for security concerns.
