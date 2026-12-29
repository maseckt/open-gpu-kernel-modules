/* Only the lookup result is supplied. Exercise the driver's actual error guards. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned NvU32;
typedef unsigned long long NvU64;
typedef uintptr_t NvUPtr;
typedef int RsResource;
typedef struct { RsResource *pResource; } Ref;
typedef struct {
    void *pMemDesc;
    struct { NvUPtr ownerToken; NvU64 originOffset, originLength; NvU32 serial, unmaps; } trace;
} Mapping;
typedef struct { Mapping *pDmaMappingList; } VM;
typedef struct { NvU64 dmaOffset, size; int *pbRetained; } Params;
enum { NV_OK, NV_ERR_INVALID_OBJECT_HANDLE, NV_ERR_INVALID_STATE };
static unsigned misses, different, residual, lookups;
static char last[512];
#define PORT_ATOMIC
#define portAtomicIncrementU32(p) (++*(p))
#define RES_GET_CLIENT_HANDLE(v) 7U
#define RES_GET_HANDLE(v) 8U
#define NV_PRINTF(level,fmt,...) do { \
    snprintf(last,sizeof(last),fmt,__VA_ARGS__); \
    misses += strstr(last,"DMA unmap miss:") != NULL; \
    different += strstr(last,"DMA owner mismatch:") != NULL; \
    residual += strstr(last,"DMA residual:") != NULL; \
} while (0)
#define NV_ASSERT(x) ((void)0)
#define NV_ASSERT_OR_RETURN(ok,e) do { if (!(ok)) return e; } while (0)
#define intermapGetDmaMapping(vm,offset) (++lookups,(vm)->pDmaMappingList)
#define intermapCreateDmaMapping(...) NV_OK
static Mapping *pDmaMappingInfo;
static int create(void *pMemoryRef, NvU64 offset, NvU64 length)
{
    int status;
/* DRIVER */

int main(void)
{
    int retained = 17;
    Ref first = {0}, second = {0};
    Mapping map = {.pMemDesc = &first};
    VM v = {0};
    Params params = {4096, 0, &retained};
    pDmaMappingInfo = &map;
    assert(!create(&first, 4096, 8192));
    destroy(&v, 7, 9);
    assert(!residual);
    for (unsigned i = 0; i < 64; i++)
        assert(lookup(&v, &params, 1, &first) == NV_ERR_INVALID_OBJECT_HANDLE);
#if NV_RM_PRESSURE_TRACE
    assert(strstr(last, "count=64\n"));
#endif
    assert(lookups == 64 && !different && retained == 17);
    v.pDmaMappingList = &map;
    assert(!lookup(&v, &params, 1, &first));
    params.pbRetained = NULL;
    assert(!lookup(&v, &params, 0, 0));
    assert(!different);
    params.size = 8192;
    assert(!lookup(&v, &params, 2, &second));
    map.pMemDesc = NULL;
    assert(lookup(&v, &params, 1, &first) == NV_ERR_INVALID_STATE);
    destroy(&v, 7, 9);
    assert(v.pDmaMappingList == &map && lookups == 68);
    printf("reports: miss=%u mismatch=%u residual=%u\n", misses, different, residual);
#if NV_RM_PRESSURE_TRACE
    assert(misses == 33 && different == 1 && residual == 1);
    assert(map.trace.ownerToken == (NvUPtr)&first && map.trace.serial == 1);
    assert(map.trace.originOffset == 4096 && map.trace.originLength == 8192);
    assert(map.trace.unmaps == 4);
    map.trace.ownerToken = 0;
    assert(lookup(&v, &params, 2, &second) == NV_ERR_INVALID_STATE);
    assert(different == 1);
#else
    assert(!misses && !different && !residual && !map.trace.serial && !map.trace.unmaps);
#endif
    return 0;
}
