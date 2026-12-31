/* Run the actual GEM transaction and server unmap call sites. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#define PAGE_SIZE 4096
#define DEFINE_RATELIMIT_STATE(n,t,b) int n=b
#define __ratelimit(n) ((*(n))-->0)
typedef unsigned long long NvU64;
typedef int NvBool;
enum { NV_OK, NV_GEM_ALLOC_NO_SCANOUT, NVKMS_KAPI_ALLOCATION_TYPE_OFFSCREEN,
       NVKMS_KAPI_ALLOCATION_TYPE_SCANOUT, NvKmsSurfaceMemoryLayoutBlockLinear,
       NvKmsSurfaceMemoryLayoutPitch };
static unsigned attempts, ok, failed, handles, shifted, completed, rejected;
static void record(const char *event, NvU64 size)
{
    assert(size == 8192);
    #define MATCH(name,var) if (!__builtin_strcmp(event, #name)) var++
    MATCH(GEM_SYSMEM_FALLBACK, attempts);
    MATCH(GEM_SYSMEM_ALLOC_OK, ok);
    MATCH(GEM_SYSMEM_ALLOC_FAIL, failed);
    MATCH(GEM_SYSMEM_HANDLE_OK, handles);
    MATCH(SHIFTED_UNMAP, shifted);
    MATCH(SHIFTED_UNMAP_OK, completed);
    MATCH(SHIFTED_UNMAP_FAIL, rejected);
}
#if NV_PRESSURE_COUNTERS
#define NV_PRESSURE_EVENT(name,size) record(#name,size)
#else
#define NV_PRESSURE_EVENT(name,size) ((void)0)
#endif
#define NV_DRM_DEV_LOG_INFO(...)
#define NV_DRM_DEV_LOG_ERR(...)
struct drm_device { bool hasVideoMemory; int pDevice; };
struct drm_file { int dummy; };
struct drm_nvidia_gem_alloc_nvkms_memory_params {
    int __pad0, __pad1, block_linear, flags, compressible, handle;
    NvU64 memory_size;
};
struct NvKmsKapiAllocateMemoryParams {
    int layout, type, *compressible;
    bool useVideoMemory;
    NvU64 size;
};
static struct nv_drm_device_dummy { int dummy; } mem;
static struct nv_drm_gem_nvkms_memory { int base; } obj;
static int bits, calls;
#define nv_drm_device drm_device
#define to_nv_device(d) (d)
#define drm_core_check_feature(...) 1
#define nv_drm_calloc(...) (&obj)
#define nv_drm_free(...)
#define __nv_drm_nvkms_gem_obj_init(...) ((bits & 4) ? -3 : 0)
#define nv_drm_gem_handle_create_drop_reference(...) ((bits & 8) ? -4 : 0)
static void *alloc(int device, struct NvKmsKapiAllocateMemoryParams *p)
{
    if (calls) assert(!p->useVideoMemory);
    return (bits & (1 << calls++)) ? &mem : NULL;
}
static void release(int device, void *memory) {}
static struct ops {
    void *(*allocateMemory)(int, struct NvKmsKapiAllocateMemoryParams *);
    void (*freeMemory)(int, void *);
} ops = {alloc, release}, *nvKms = &ops;
#define serverInterUnmap_Prologue(s,p) ((p)->dmaOffset -= delta, prologue)
#define serverInterUnmapInternal(...) result
/* DRIVER */

int main(void)
{
    for (int video = 0; video < 2; video++)
    for (int offscreen = 0; offscreen < 2; offscreen++)
    for (bits = 0; bits < 16; bits++) {
        struct drm_device dev = {video};
        struct drm_nvidia_gem_alloc_nvkms_memory_params req = {.flags=offscreen,.memory_size=8192};
        attempts = ok = failed = handles = calls = 0;
        int rc = nv_drm_gem_alloc_nvkms_memory_ioctl(&dev, &req, NULL);
        int retry = !(bits & 1) && offscreen;
        int success = (bits & 1) || (retry && (bits & 2));
        assert(calls == 1 + retry);
        assert(rc == (!success ? -EINVAL : bits & 4 ? -3 : bits & 8 ? -4 : 0));
        assert(attempts == (NV_PRESSURE_COUNTERS && video && retry));
        assert(ok == (attempts && success) && failed == (attempts && !success));
        assert(handles == (attempts && !rc));
    }
    for (int change = 0; change < 2; change++)
    for (int pre = 0; pre < 2; pre++)
    for (int rc = 0; rc < 2; rc++) {
        shifted = completed = rejected = 0;
        assert(unmap(change * 4096, pre, rc) == (pre ? pre : rc));
        assert(shifted == (NV_PRESSURE_COUNTERS && change && !pre));
        assert(completed == (shifted && !rc) && rejected == (shifted && rc));
    }
    puts("GEM 64 + server unmap 8 OK");
}
