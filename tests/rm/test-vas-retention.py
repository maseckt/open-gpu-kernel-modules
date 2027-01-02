"""Check RS rollback when VAS lookup fails before an explicit unmap."""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]) / "src/nvidia/src"
vm = (src / "kernel/mem_mgr/virtual_mem.c").read_text()
rs = (src / "libraries/resserv/src/rs_server.c").read_text()
start = vm.index("static NvBool\n_virtmemAlignPartialUnmap\n")
helpers = vm[start:vm.index("\n}",vm.index("\nvirtmemAlignPartialUnmapRange\n",start))+2]
body = rs[rs.index("static NV_STATUS\nserverInterUnmapMapping\n"):rs.index("\nNV_STATUS\nserverInterUnmap\n")]
unmap = vm.split("\nvirtmemUnmapFrom_IMPL\n")[1]
lookup = unmap[unmap.index("    status = vaspaceGetByHandleOrDeviceDefault"):unmap.index("    // Get DMA mapping info.")]

# Model one RS entry and the DMA lookup. Use the checkout's range helpers,
# VAS error branch and ResServ unmap functions for all decisions.
code = r"""

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned NvU32;
typedef unsigned long long NvU64;
typedef int NvBool, NV_STATUS, RsClient, RsServer;
enum { NV_OK, NV_ERR_INVALID_ARGUMENT, NV_ERR_INVALID_STATE, NV_ERR_OBJECT_NOT_FOUND };
#define NV_TRUE 1
#define NV_FALSE 0
#define RS_STANDALONE 0
#define PORT_ATOMIC
#define portAtomicIncrementU32(p) (++*(p))
static char msg[512];
#define NV_PRINTF(l, ...) snprintf(msg, sizeof msg, __VA_ARGS__)
#define NV_ASSERT assert
#define NV_ASSERT_OK_OR_GOTO(s, x, l)                                                          \
    do {                                                                                       \
        s = (x);                                                                               \
        if (s)                                                                                 \
            goto l;                                                                            \
    } while (0)
#define NV_ASSERT_OK_OR_RETURN(x)                                                              \
    do {                                                                                       \
        int rc = (x);                                                                          \
        if (rc)                                                                                \
            return rc;                                                                         \
    } while (0)
#define NV_ASSERT_TRUE_OR_GOTO(s, x, y, l)                                                     \
    do {                                                                                       \
        if (!(x)) {                                                                            \
            s = y;                                                                             \
            goto l;                                                                            \
        }                                                                                      \
    } while (0)
#define NV_CHECK_TRUE_OR_GOTO(s, lv, x, y, l) NV_ASSERT_TRUE_OR_GOTO(s, x, y, l)
#define NV_CHECK_OR_RETURN(l, x, y)                                                            \
    do {                                                                                       \
        if (!(x))                                                                              \
            return y;                                                                          \
    } while (0)
#define NV_ASSERT_OR_RETURN(x, y) NV_CHECK_OR_RETURN(0, x, y)
#define portSafeAddU64(a, b, c) (!__builtin_add_overflow(a, b, c))
#define NV_MIN(a, b) ((a) < (b) ? (a) : (b))
#define NV_MAX(a, b) ((a) > (b) ? (a) : (b))
typedef struct Ref RsResourceRef;
typedef struct {
    NvU64 dmaOffset, size;
    void *pMemDesc;
    RsResourceRef *pMapperRef, *pMappableRef, *pContextRef;
    unsigned flags, flags2;
} RsInterMapping;
typedef struct {
    RsInterMapping *only;
    int count;
} RsInterMappingMap;
struct Ref {
    RsInterMappingMap *interMappingContextMap;
    int hResource;
    void *pResource;
};
typedef struct {
    NvU64 dmaOffset, size;
    unsigned hClient, hMapper, hDevice, hMappable;
    int *pbRetained;
    void *pMemDesc;
} RS_INTER_UNMAP_PARAMS;
static RsInterMappingMap tree;
static RsInterMapping original, children[2];
static int created, destroyed, err, called, restore;
static RsInterMappingMap *context(RsInterMappingMap **p, int h) { return *p; }
static RsInterMapping *exact(RsInterMappingMap *p, NvU64 va) {
    return p->only->dmaOffset == va ? p->only : NULL;
}
#define mapFind(m, k)                                                                          \
    _Generic((m), RsInterMappingMap * *: context, RsInterMappingMap *: exact)(m, k)
#define mapFindLEQ(m, k) ((m)->only->dmaOffset <= (k) ? (m)->only : NULL)
#define mapFindGEQ(m, k) ((m)->only->dmaOffset >= (k) ? (m)->only : NULL)
#define mapNext(m, p) NULL
#define mapCount(m) ((m)->count)
#define mapDestroy(m) assert((m)->count == 0)
#define mapRemove(a, b) (*(a) = NULL)
#define resIsPartialUnmapSupported(r) 1

#define refCreateInterMapping(s, r, out) (*(out) = &children[created++], 0)
#define refRemoveInterMapping(r, m, k) (--tree.count)
#define refAddInterMapping(r, m, d, c, p) (restore += ((p) == &original), ++tree.count, 0)
#define refDestroyInterMapping(s, r, p) (destroyed += ((p) == &original))

#define RM_PAGE_SIZE 4096ULL
#define NV_U64_MAX (~0ULL)
#define ONEBITSET(x) ((x) && !((x) & ((x) - 1)))
#define NV_ALIGN_DOWN64(x, a) ((x) & ~((a) - 1))
#define NV_ALIGN_UP64(x, a) NV_ALIGN_DOWN64((x) + (a) - 1, a)
typedef int OBJGPU;
typedef struct {
    int bReserveVaOnAlloc;
} VirtualMemory, RsResource;
typedef struct {
    NvU64 Size;
    OBJGPU *pGpu;
} Desc;
typedef struct {
    int bP2P, Flags;
    NvU64 DmaOffset, mapPageSize;
    Desc *pMemDesc;
} CLI_DMA_MAPPING_INFO;
static CLI_DMA_MAPPING_INFO dma;
static int host, blocked, missing;
static NvU64 page;
#define dynamicCast(p, t) ((t *)(p))
#define _virtmemUsesHostManagedVas(p) host
#define _virtmemMappingForbidsPartialUnmap(...) blocked
#define IS_VIRTUAL_WITH_SRIOV(p) 0
#define RMCFG_FEATURE_PLATFORM_MODS 0
#define FLD_TEST_DRF(...) 0
#define memdescGetPageSize(...) page
#define intermapGetDmaMapping(v, lo) (missing ? NULL : &dma)
""" + helpers + r"""


#undef FLD_TEST_DRF
#define _P2P_ENABLE 1
#define _NONE 0
#define _KERNEL_MAPPING 2
#define _ENABLE 2
#define FLD_TEST_DRF(n, f, key, value, x) (((x) & (key)) == (value))
#define vaspaceGetByHandleOrDeviceDefault(...) err
static int mode;
static int clientInterUnmap(RsClient *client, RsResourceRef *ref,
                            RS_INTER_UNMAP_PARAMS *pParams) {
    VirtualMemory *pVirtualMemory = ref->pResource;
    struct {
        int bRpcAlloc;
    } mem = {mode == 1}, *pMemory = &mem;
    CLI_DMA_MAPPING_INFO *pDmaMappingInfo = NULL;
    int bIsIndirectPeer = mode == 2, status = 0;
    NvU64 dmaOffset = pParams->dmaOffset;
    assert(dmaOffset == 65536 && pParams->size == 196608);
    called++;

""" + lookup + r"""
    abort();
}
""" + body + r"""

int main(void) {
    int failures = 0, controls = 0;
    // Exact local mapping, RPC, indirect peer, unreserved VA, size mismatch,
    // missing DMA, P2P descriptor, P2P flag, kernel flag, wrong base, missing descriptor.
    for (mode = 0; mode < 11; mode++)
        for (int explicit = 0; explicit < 2; explicit ++)
            for (int sized = 0; sized < 2; sized++)
                for (err = 10; err < 16; err++) {
                    VirtualMemory vm = {mode != 3};
                    RsResourceRef ref = {&tree, 1, &vm};
                    original = (RsInterMapping){65536, 196608, NULL, &ref, &ref, &ref, 0, 0};
                    tree = (RsInterMappingMap){&original, 1};
                    int retained = 0;
                    RS_INTER_UNMAP_PARAMS p = {65536, sized ? 196608 : 0,          1,   2, 3,
                                               4,     explicit ? &retained : NULL, NULL};
                    Desc desc = {mode == 4 ? 131072 : 196608, NULL};
                    missing = mode == 5;
                    dma = (CLI_DMA_MAPPING_INFO){mode == 6,
                                                 mode == 7   ? 1
                                                 : mode == 8 ? 2
                                                             : 0,
                                                 mode == 9 ? 0 : 65536, 4096,
                                                 mode == 10 ? NULL : &desc};
                    created = destroyed = restore = called = 0;
                    int rc = serverInterUnmapInternal(NULL, NULL, &ref, &ref, &p);
                    assert(rc == err && called == 1 && !created && tree.count == restore &&
                           destroyed == !restore);
                    if (!mode && explicit && !sized)
                        failures += !restore;
                    else {
                        assert(restore == sized);
                        controls++;
                    }
                }
    printf("size-zero RS losses=%d/6 controls=%d\n", failures, controls);
    assert(controls == 258);
    return failures != 0;
}
"""

failed = []
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "retention"
    for cc in ("gcc", "clang"):
        for trace in (0, 1):
            subprocess.run([cc, "-std=c17", "-no-pie", "-fsanitize=address,undefined",
                            "-fno-sanitize-recover=all", f"-DNV_RM_PRESSURE_TRACE={trace}",
                            "-x", "c", "-", "-o", exe], input=code, text=True, check=True)
            if subprocess.run([exe], timeout=10).returncode:
                failed.append(f"{cc} trace={trace}")
if failed:
    sys.exit("RS retention failed: " + ", ".join(failed))
