#include <assert.h>
#include <stdio.h>
typedef unsigned long long NvU64;
typedef int NvBool;
enum { NV_OK=0, NV_FALSE=0, NV_TRUE=1 };
static int SYSMEM_PAGE_RETRY, SYSMEM_RETRY_OK, SYSMEM_RETRY_FAIL;
#define NV_PRESSURE_COUNTERS 1
#define NV_PRESSURE_EVENT(id,bytes) do { assert((bytes)==8192); id++; } while(0)
#define _sysmemGetNextSmallestPageSize(...) (available-- > 0 ? 4096 : 0)
#define memdescFree(...)
#define memdescDestroy(...)
#define memmgrFreeScanoutCarveoutRegionResources(...)
#define NV_CHECK_OK_OR_GOTO(s,level,rc,label) do { if (rc) goto label; } while(0)
#define NV_PRINTF(...)
static int run(int remaining, int available, int bScanoutCarveoutAllocated, int late)
{
    int bRetry = 1, rmStatus;
    struct { NvU64 size; void *pMemDesc; } request = {8192}, *pAllocData=&request, *pAllocRequest=&request;
    void *pMemDesc;
/* DRIVER */

int main(void)
{
    /* failures, smaller sizes, carveout, late error, status, attempts, ok, fail */
    static const int cases[][8] = {
        {0,2,0,0, 0,0,0,0}, {1,0,0,0, 1,0,0,0}, {1,1,1,0, 1,0,0,0},
        {1,1,0,0, 0,1,1,0}, {2,2,0,0, 0,2,1,0}, {3,2,0,0, 1,2,0,1},
        {1,1,0,1, 1,1,0,1}, {0,1,0,1, 1,0,0,0}
    };
    for (unsigned i=0; i<sizeof(cases)/sizeof(*cases); i++) {
        const int *c = cases[i];
        SYSMEM_PAGE_RETRY = SYSMEM_RETRY_OK = SYSMEM_RETRY_FAIL = 0;
        assert(run(c[0],c[1],c[2],c[3]) == c[4]);
        assert(SYSMEM_PAGE_RETRY == c[5] && SYSMEM_RETRY_OK == c[6] && SYSMEM_RETRY_FAIL == c[7]);
    }
    puts("8 sysmem retry paths OK");
}
