#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>

#define NV_DRM_SYNCOBJ_FEATURES_PRESENT
struct drm_device;
struct drm_file;
struct drm_nvidia_semsurf_fence_wait_params { int pre_wait_value,post_wait_value; };
struct drm_nvidia_semsurf_export_to_syncobj_point_params { uint64_t syncobj_point; };
struct nv_drm_sync_fd_wait_data { void *ctx; int pre_wait_value,post_wait_value; };
static struct nv_drm_device { void *pDevice; } device={&device};
static int nv_drm_semsurf_fence_ctx_ops;
static struct nv_drm_fence_context { int *ops; } context;
static struct dma_fence { int refs; } real;
static struct drm_syncobj { int refs; } obj;
struct dma_fence_chain { int unused; };
enum { OK, NO_CTX, WRONG, ALLOC, BAD_FD, SIGNALED, NO_OBJ, FENCE, ORDER };
static int fault,ctxrefs,chains,invalid,added,replaced,work,errors;
#define NV_DRM_DEV_LOG_ERR(...)
#define NV_DRM_LOG_ERR(...)
#define to_nv_device(d) (&device)
#define to_semsurf_fence_ctx(c) NULL
#define __nv_drm_fence_context_lookup(...) (fault==NO_CTX ? NULL : (ctxrefs++,&context))
#define nv_drm_gem_object_unreference_unlocked(...) ctxrefs--
#define drm_syncobj_find(...) (fault==NO_OBJ ? NULL : (obj.refs++,&obj))
#define drm_syncobj_put(o) ((o)->refs--)
#define nv_drm_calloc(n,s) (fault==ALLOC ? NULL : calloc(n,s))
#define nv_drm_free free
#define nv_drm_workthread_work_init(...)
#define spin_lock_irqsave(...)
#define spin_unlock_irqrestore(...)
#define list_add(...)
#define nv_drm_sync_file_get_fence(...) (fault==BAD_FD ? NULL : (real.refs++,&real))
static void *queued;
#define dma_fence_add_callback(...) (fault==SIGNALED ? -ENOENT : (queued=wait_data,0))
#define __nv_drm_semsurf_wait_fence_work_cb(w) (work++,free(w))
#define PTR_ERR(x) ((intptr_t)(x))
#define IS_ERR(x) ((uintptr_t)(x)>=(uintptr_t)-4095)
#define __nv_drm_semsurf_fence_ctx_create_fence(...) \
    (fault==FENCE ? (struct dma_fence *)(intptr_t)-EIO : (real.refs++,&real))
static void dma_fence_put(struct dma_fence *f)
{
    if(f!=&real) invalid++; else real.refs--;
}
static struct dma_fence_chain chain_slot;
#define dma_fence_chain_alloc() (fault==ALLOC ? NULL : (chains++,&chain_slot))
#define kzalloc(...) dma_fence_chain_alloc()
#define dma_fence_chain_free(c) do { assert((c)==&chain_slot); chains--; } while(0)
#define kfree(c) dma_fence_chain_free(c)
#define drm_syncobj_add_point(o,c,f,p) do { added++; dma_fence_chain_free(c); } while(0)
#define drm_syncobj_replace_fence(o,f) replaced++
/* DRIVER */

int main(void)
{
    int total=0;
    for(fault=OK;fault<=ORDER;fault++) {
        context.ops=fault==WRONG ? NULL : &nv_drm_semsurf_fence_ctx_ops;
        if(fault!=NO_OBJ && fault!=FENCE) {
            struct drm_nvidia_semsurf_fence_wait_params wait={1,fault==ORDER?1:2};
            int want=fault==SIGNALED || fault==OK ? 0 : fault==ALLOC?-ENOMEM:-EINVAL;
            work=0;
            int ret=nv_drm_semsurf_fence_wait_ioctl(NULL,&wait,NULL);
            assert((queued!=NULL)==(fault==OK));
            if(queued) { free(queued); queued=NULL; dma_fence_put(&real); }
            errors+=ret!=want || work!=(fault==SIGNALED) || ctxrefs || real.refs;
            total++;
        }
        if(fault==BAD_FD || fault==SIGNALED || fault==ORDER) continue;
        for(int point=0;point<2;point++) {
            struct drm_nvidia_semsurf_export_to_syncobj_point_params p={point};
            int want=fault==NO_CTX || fault==WRONG ? -EINVAL : fault==NO_OBJ ? -ENOENT :
                     fault==FENCE ? -EIO : fault==ALLOC && point ? -ENOMEM : 0;
            added=replaced=invalid=chains=0;
            int ret=nv_drm_semsurf_export_to_syncobj_point_ioctl(NULL,&p,NULL);
            errors+=ret!=want || invalid || chains || real.refs || obj.refs || ctxrefs ||
                    added!=(!want && point) || replaced!=(!want && !point);
            total++;
        }
    }
    printf("syncobj/wait failures=%d/%d\n",errors,total);
    return errors!=0;
}
