# Host regression tests

Run these checks from the repository root on Linux. They need Python 3,
`gcc` and `clang` on `PATH`, plus the AddressSanitizer and UndefinedBehaviorSanitizer
runtimes. Both compilers must accept `-std=c23` for the GSP test. The tests
compile and execute C fragments from the checkout, so use a trusted tree
and an unprivileged account. No GPU or kernel headers are required.

```sh
set -eu
export UBSAN_OPTIONS=halt_on_error=1
for test in guards split vas unmap; do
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
| [split](tests/rm/test-split.py) | 64 DMA splits, device and DMA insertion failures, GVAS split success and both allocation failures |
| [vas](tests/rm/test-vas.py) | 12 pre-walk cases and three simulated late TLB failures |
| [unmap](tests/rm/test-unmap.py) | Range alignment, shifted full unmaps, metadata copying and retention on failure |
| [gsp](tests/rm/test-gsp.py) | 36 combinations of timeout count, callback presence and poll result |

The `Known limitation: 3 TLB errors` line is expected. Those cases verify
that a late error can occur after the tree changes. They demonstrate the
[remaining rollback problem](PATCHES.md#review-boundaries).

The split test uses the driver's tree implementation with ASan and UBSan.
The other tests use UBSan. GPU operations, firmware replies and locking are
simulated. A passing run cannot establish hardware recovery, concurrency
safety or performance.

## Reporting a regression

Include the commit ID, failing command, compiler versions and the smallest
relevant output. Remove personal paths, device identifiers and credentials
before posting. Use [private reporting](SECURITY.md) for security concerns.
