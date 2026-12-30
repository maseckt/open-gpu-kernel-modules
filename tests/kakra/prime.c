#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef int NV_STATUS, nv_dma_device_t;
typedef uintptr_t NvP64, NvUPtr;
enum { NV_OK, NV_ERR_INVALID_ARGUMENT, NV_ERR_INVALID_DEVICE, PAGE_SIZE=4096 };
#define NV_API_CALL
#define NV_DMA_DEV_PRINTF(...)
#define NV_DRM_DEV_LOG_ERR(...)
#define WARN_ON(x) assert(!(x))
#define BUG_ON(x) do { if (x) bugs++; } while(0)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
struct module { int refs; };
struct ops { struct module *owner; };
struct driver { struct ops *fops; };
struct drm_device { struct driver *driver; };
struct drm_gem_object { struct drm_device *dev; int refs; };
struct sg_table { int unused; };
struct nv_drm_gem_dma_buf {
    struct { struct drm_gem_object base; } base;
    struct sg_table *sgt;
};
struct dma_buf { size_t size; };
struct dma_buf_attachment { struct dma_buf *dmabuf; };
static struct nv_drm_device { void *pDevice; } device;
static struct module owner, retired;
static struct ops ops={&owner}, poison_ops={&retired};
static struct driver driver={&ops}, poison_driver={&poison_ops};
static struct drm_device dev={&driver}, poison={&poison_driver};
static int fail, bugs, errors, calls, modeset, allocations;
static size_t limit;
static int try_module_get(struct module *m) { if(fail) return 0; m->refs++; return 1; }
static void module_put(struct module *m) { m->refs--; }
#define drm_gem_object_get(g) ((g)->refs++)
static void nv_dma_gem_object_put_unlocked(struct drm_gem_object *g)
{
    assert(owner.refs==1);
    // Retire the object without freeing storage to detect late owner lookup.
    if (!--g->refs) g->dev=&poison;
}
static struct NvKmsKapiMemory *get(void *d, NvP64 ptr, size_t last)
{
    calls++; limit=last; return NULL;
}
static struct { typeof(get) *getSystemMemoryHandleFromDmaBuf; } api={get}, *nvKms=&api;
#define to_nv_device(d) (&device)
#define drm_core_check_feature(...) modeset
#define nv_drm_calloc(n,s) (allocations++,fail ? NULL : calloc(n,s))
#define nv_drm_gem_object_init(d,g,ops,s,m) ((g)->base.dev=dev)
/* DRIVER */

int main(void)
{
    struct sg_table table={0};
    nv_dma_device_t dma=0;
    for (int refs=0;refs<=1;refs++) {
        struct drm_gem_object gem={&dev,refs};
        owner.refs=retired.refs=0;
        fail=1;
        assert(nv_dma_import_sgt(&dma,&table,&gem)==NV_ERR_INVALID_DEVICE);
        assert(gem.refs==refs && !owner.refs);
        fail=0;
        assert(nv_dma_import_sgt(&dma,&table,&gem)==NV_OK);
        nv_dma_release_sgt(&table,&gem);
        errors+=gem.refs!=refs || owner.refs || retired.refs;
    }
    nv_dma_release_sgt(NULL,NULL);
    size_t sizes[]={0,1,PAGE_SIZE-1,PAGE_SIZE,PAGE_SIZE+1,2*PAGE_SIZE};
    for (modeset=0;modeset<2;modeset++)
    for (fail=0;fail<2;fail++)
    for (int i=0;i<6;i++) {
        struct dma_buf buf={sizes[i]};
        struct dma_buf_attachment attach={&buf};
        int valid=buf.size && !(buf.size%PAGE_SIZE);
        int want=!valid ? -EINVAL : fail ? -ENOMEM : 0;
        bugs=calls=allocations=0;
        struct drm_gem_object *g=nv_drm_gem_prime_import_sg_table(&dev,&attach,&table);
        int success=g && (uintptr_t)g<(uintptr_t)-4095;
        errors+=bugs || allocations!=valid || calls!=(modeset && !want) ||
                (calls && limit!=buf.size-1) ||
                (want ? g!=ERR_PTR(want) : !success);
        if (success) free(g);
    }
    printf("PRIME failures=%d/26\n",errors);
    return errors!=0;
}
