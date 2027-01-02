# Host regression tests

Run the commands below from the repository root on Linux. Use a trusted
checkout and an unprivileged account. The scripts compile and run C code
from the checkout. They need Python 3, Git, GCC and Clang with C17 support,
plus the AddressSanitizer and UndefinedBehaviorSanitizer runtimes. They
require neither a GPU nor kernel headers.

## Run the RM checks

Use a full clone for `check-series.py`. It replays committed driver changes
in a temporary Git index and checks the syntax of changed RM sources with
both compilers. The replay ends at `HEAD`. The fragment tests below read
working files, so they also exercise local edits.

```sh
set -eu
export ASAN_OPTIONS=detect_leaks=1
export UBSAN_OPTIONS=halt_on_error=1
python3 tests/rm/check-series.py
python3 tests/rm/test-rmmsg.py
for test in guards split flags vas unmap vas-retention; do
    python3 "tests/rm/test-$test.py" .
done
python3 tests/rm/test-gsp.py src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c
```

Each test runs with GCC and Clang. A nonzero exit can indicate a failed
assertion, a toolchain error or a change to the source layout that prevents
the script from extracting a function. Check the first diagnostic.

| Script | Expected coverage per compiler |
| --- | --- |
| [rmmsg](tests/rm/test-rmmsg.py) | Release warning filters for the selected compiler |
| [guards](tests/rm/test-guards.py) | 16 channel cleanup and 13 range validation cases |
| [split](tests/rm/test-split.py) | 64 DMA cases, original mapping visibility, three alignment conflicts, registration failures and GVAS splits |
| [flags](tests/rm/test-flags.py) | Six automatic cleanups, six failed-map rollbacks and four explicit requests per ResServ configuration |
| [vas](tests/rm/test-vas.py) | 12 pre-walk cases and three simulated late TLB failures |
| [unmap](tests/rm/test-unmap.py) | Range alignment, shifted full unmaps, metadata copying and retention on failure |
| [VAS lookup failure](tests/rm/test-vas-retention.py) | Six VAS lookup errors and 258 controls per trace setting, with the original error returned to the caller |
| [gsp](tests/rm/test-gsp.py) | 36 combinations of timeout count, callback presence and poll result |

The split, flags, VAS retention and message filter tests use ASan and
UBSan. The other RM fragment tests use UBSan. The retention test runs with
`NV_RM_PRESSURE_TRACE` set to both 0 and 1. It models one ResServ entry
and a DMA lookup. An exact local size-zero request must keep the original
entry on lookup failure. The controls include automatic teardown, sized
requests, mismatched ranges, RPC, indirect peers, P2P and kernel mappings.

Expect `Known limitation: 3 TLB errors` from the VAS test. It checks that
a simulated invalidation failure can occur after the mapping tree changes.
See [rollback limits](PATCHES.md#review-boundaries). The VAS retention test
covers a different failure, before unmap begins.

## Run the integration suites

```sh
python3 tests/experimental/run.py
python3 tests/experimental/display.py . dp
python3 tests/experimental/display.py . flip
python3 tests/kakra/run.py
python3 tests/kakra/alloc.py .
python3 tests/kakra/retry.py .
```

The [display tests](tests/experimental/display.py) check inactive DisplayPort
membership, duplicate insertion and pause cleanup. The FlipLock test checks
head state and kickoff counts across 65,536 combinations per compiler.
Both use simulated hardware.

The experimental suite includes the [NVKMS device tests](tests/kapi-device/README.md).
It checks descriptor cleanup, PCIe recovery decisions, ISR lock release,
fence references, timeouts and deferred GSP reporting. Four producers feed
one worker. Delivered and explicitly discarded reports must total 40,000
per compiler. Scheduling determines the split. Fence tests cover pending
lists, sequence wrap, external references and delayed release.

The [kakra integrations](PATCHES.md#selected-fixes-from-kakras-6208502-series)
use GCC and Clang with ASan and UBSan. The allocation scripts check how the
driver selects an allocator, clears memory, sets GFP flags and unwinds errors.

### Display and events

- The event tests exercise all 32 display bits. A thread pauses publication
  before it queues hotplug and content protection work during teardown.
  The tests check immediate flips, repeated notifications and the lifetime
  of topology snapshots. Events for one display can coalesce.
- Two simulated heads receive one or two plane events with an older commit
  still queued. Cases include apply rejection, late syncpt errors, failed
  vblank acquisition and completion before apply returns. The tests assume
  that rejected applies generate no further hardware events.
- Plane tests cover matrix ownership, refused grants and interrupted locks.
  The lock models include the legacy mutex and the DRM helper that writes
  its result into the caller's status variable.
- Timer tests use Linux dispatch and free routines for fired and canceled
  timers and a failed refresh reschedule. LUT tests fail each allocation in
  turn and cover console teardown, bypass, HDR and client LUTs.
- Other cases cover repeated NISO teardown, cached and failed CE queries,
  missing and present display channels and both IRQ macros at two bit positions.

### Memory and synchronization

- BAR1 tests exercise map and unmap with shared references, two contexts,
  untracked ranges and allocator failures. DMA-BUF tests import descriptors
  and pointers, fail attachment and mapping, and check sizes near 4 GiB.
  They cover 4 KiB and 64 KiB alignment and short, exact and excess scatterlists.
  The sizes are synthetic. The tests never program an IOMMU.
- PRIME tests check the owner's lifetime on shared and final GEM release,
  invalid sizes, failed allocations and optional KAPI handles. Semaphore tests
  cover duplicate updates and handles, failed listener and wait setup,
  pending and signaled waits, binary replacement and timeline chains with
  both allocation APIs.
- MemoryMapper tests check worker allocation, lock creation and dependency
  failure before the first queued job. CE and engine tests check completion
  teardown order, skipped registration, allocation and control errors,
  redirected or missing lookups and removal during simulated notification.
  They assume live engine lists and successful RM event release.
- Descriptor tests check callback order for parent chains of 256 and 16,384
  nodes, shared parents, preallocated children and a standby buffer.
- DMA tests check lookup errors, unknown or different resource references,
  residual trees and sampling at 64 misses with tracing on and off. The RM
  split test checks gaps, address reuse, adjacent entries and the origin of
  temporary and surviving fragments after allocation or unmap failures.
- Counter tests cover GEM allocation and handle failures, shifted unmaps,
  accounting limits and system memory retries. Four threads issue 40,000
  updates per compiler. Both proc readers use a `seq_file` substitute.
  The tests compare the two counter headers.

## Run the pressure and VA checks

```sh
python3 tests/pressure/deferred.py
python3 tests/pressure/scrub.py
python3 tests/pressure/pma_reports.py
python3 tests/pressure/account_queue.py
for test in attrs lineage eviction gem free_worker blocks cache_ranges trim reserve \
            pool_setup pool_cycles pool_node pool_handle eviction_bounds \
            gem_alignment gem_ratelimit tail; do
    python3 "tests/pressure/$test.py" .
done
python3 tools/va/wire.py
python3 -m unittest discover -s tools/va
```

See [Diagnostics](DIAGNOSTICS.md) for counter definitions and trace limits.
Host substitutes stand in for kernel services, hardware, firmware and locks.
These checks cannot establish GPU performance, live PCIe recovery, interrupt
timing, MST or HDCP behavior, suspend and resume, RCU grace periods,
concurrent teardown or safe module removal.

## GitHub Actions

[RM checks](https://github.com/maseckt/open-gpu-kernel-modules/actions/workflows/rm.yml)
runs on pushes to `patched-620.85.02`, `experimental` and `diagnostics-620`.
Pull requests targeting the first two branches run the same [workflow](.github/workflows/rm.yml).

To check patch context on another release, choose **Run workflow** and
enter an NVIDIA tag such as `620.85.02`. The extra replay applies the series
to that tag in a temporary index. Syntax checks and tests still use the
selected fork branch. The workflow never installs modules or publishes packages.

## Reporting a regression

Include the commit ID, command, compiler versions and the first relevant
diagnostic. Remove personal paths, device identifiers, addresses, handles
and credentials. Report security concerns [privately](SECURITY.md).
