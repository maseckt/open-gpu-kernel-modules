/* Host atomic and seq_file substitutes for the real counter and reader code. */
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
typedef unsigned NvU32;
typedef unsigned long long NvU64;
typedef _Atomic NvU64 atomic64_t;
#define atomic64_inc(p) atomic_fetch_add(p,1)
#define atomic64_add(n,p) atomic_fetch_add(p,n)
#define atomic64_read atomic_load
#define atomic64_set atomic_store
#define NV_API_CALL
#define EXPORT_SYMBOL(x)
#define NV_DEFINE_SINGLE_NVRM_PROCFS_FILE(x)
static atomic64_t tick;
#define ktime_get_ns() (1 + atomic_fetch_add(&tick,1))
struct seq_file { char buf[4096]; };
#define seq_printf(s,...) do { \
    size_t pos = strlen((s)->buf); \
    int n = snprintf((s)->buf+pos, sizeof((s)->buf)-pos, __VA_ARGS__); \
    assert(n > 0 && pos+n < sizeof((s)->buf)); \
} while (0)
typedef int NV_STATUS;
enum { NV_OK, NV_ERR_NO_MEMORY, NV_ERR_RESOURCE_ACCOUNTING_HARD_LIMIT_EXCEEDED, OTHER };
static int charges;
#define IS_MIG_ENABLED(gpu) 0
#define memacctTryCharge(...) (++charges, chargeResult)
#define NV_CHECK_OK_OR_RETURN(level,expr) do { int rc=(expr); if (rc) return rc; } while (0)
/* DRIVER */

static void check(unsigned id, NvU64 count, NvU64 bytes)
{
    NvU64 n, b, t;
    os_vram_pressure_get(id,&n,&b,&t);
    assert(n == count && b == bytes && !!t == !!n);
}
static void *writer(void *arg)
{
    for (int i=0; i<10000; i++)
        NV_PRESSURE_EVENT(DMA_MAP_FAIL, 1ULL << 32);
    return NULL;
}
int main(void)
{
    os_vram_pressure_event(NV_VRAM_PRESSURE_EVENT_COUNT, 7);
    check(~0U,0,0);
    check(NV_VRAM_PRESSURE_EVENT_COUNT,0,0);
    for (int charge=0; charge<4; charge++)
    for (int status=0; status<4; status++) {
        assert(video(charge,status) == (charge ? charge : status));
    }
    assert(charges == 16);
    check(NV_VRAM_PRESSURE_VIDMEM_NO_MEMORY,5,5*4096);
    check(NV_VRAM_PRESSURE_VIDMEM_HARD_LIMIT,5,5*4096);
    pthread_t workers[4];
    for (int i=0; i<4; i++) assert(!pthread_create(&workers[i],NULL,writer,NULL));
    for (int i=0; i<4; i++) assert(!pthread_join(workers[i],NULL));
    check(NV_VRAM_PRESSURE_DMA_MAP_FAIL,40000,40000ULL << 32);
    struct seq_file a={0}, b={0};
    assert(!nv_procfs_read_vram_pressure(&a,NULL));
    assert(!nv_procfs_read_fix_hits(&b,NULL));
    assert(strstr(a.buf,"\ndma_map_fail 40000 171798691840000 "));
    assert(strstr(b.buf,"\nshifted_unmap_ok 0 0 0\n"));
    assert(!strstr(a.buf,"shifted_unmap") && !strstr(b.buf,"dma_map_fail"));
    assert(sizeof(nv_pressure_names)/sizeof(*nv_pressure_names)==NV_VRAM_PRESSURE_EVENT_COUNT);
    for (unsigned i=0; i<NV_VRAM_PRESSURE_EVENT_COUNT; i++) {
        assert(nv_pressure_names[i]);
        for (unsigned j=0; j<i; j++) assert(strcmp(nv_pressure_names[i],nv_pressure_names[j]));
    }
    puts("16 charge paths, 40000 increments, two proc readers OK");
}
