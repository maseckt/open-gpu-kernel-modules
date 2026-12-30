#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>

struct drm_modeset_acquire_ctx { int unused; };
struct drm_device { struct { struct drm_modeset_acquire_ctx *acquire_ctx; } mode_config; };
struct drm_nvidia_grant_permissions_params { int fd; };
static struct nv_drm_device {
    bool subOwnershipGranted, enable_event_handling;
    void *pDevice;
} device;
static int lock_result, allow, attempts, disabled, unlocks;
static int grant(int fd, void *p) { attempts++; return allow; }
static struct { typeof(grant) *grantSubOwnership; } api={grant}, *nvKms=&api;
#define to_nv_device(d) (&device)
#define NV_TRUE true
#define NV_DRM_DEV_LOG_ERR(...)
#define mutex_lock(...)
#define mutex_unlock(...) unlocks++
// Linux writes the lock result to ret even when acquisition succeeds.
#define DRM_MODESET_LOCK_ALL_BEGIN(d,c,f,r) do { if ((r=lock_result)) goto modeset_lock_fail; } while(0)
#define DRM_MODESET_LOCK_ALL_END(d,c,r) modeset_lock_fail: unlocks++
#define nv_drm_atomic_helper_disable_all(d,c) (disabled++,0)
#define atomic_set(p,v) (*(p)=(v))
typedef struct { int *fmt_ctm, *lms_ctm; } Plane;
#define drm_property_blob_get(p) (++*(p))
#define drm_property_blob_put(p) do { if(p) --*(p); } while(0)
/* DRIVER */

int main(void)
{
    struct drm_device dev={0};
    struct drm_nvidia_grant_permissions_params params={0};
    int colors=0, grants=0, cases=0;
    for(int mask=0;mask<4;mask++) {
        int fmt=!!(mask&1),lms=!!(mask&2);
        Plane src={fmt?&fmt:NULL,lms?&lms:NULL}, dst={0};
        duplicate(&dst,&src);
        int bad=dst.fmt_ctm!=src.fmt_ctm || dst.lms_ctm!=src.lms_ctm ||
                fmt!=2*!!(mask&1) || lms!=2*!!(mask&2);
        destroy(&src);
        bad |= fmt!=!!(mask&1) || lms!=!!(mask&2);
        destroy(&dst);
        colors+=bad || fmt || lms;
    }
    int locks[]={0,
#if NV_DRM_MODESET_LOCK_ALL_END_ARGUMENT_COUNT == 3
                 -EINTR,-ENOMEM,
#endif
    };
    for(int i=0;i<sizeof(locks)/sizeof(*locks);i++)
    for(int held=0;held<2;held++)
    for(allow=0;allow<2;allow++) {
        lock_result=locks[i];
        attempts=disabled=unlocks=0;
        device=(struct nv_drm_device){held,true,NULL};
        int want=lock_result?lock_result:held||!allow?-EINVAL:0;
        int rc=nv_drm_grant_sub_ownership(&dev,&params);
        grants+=rc!=want || attempts!=(!held&&!lock_result) || disabled!=!want ||
                device.subOwnershipGranted!=(held||!want) ||
                device.enable_event_handling!=!!want || unlocks!=1;
        cases++;
    }
    printf("color failures=%d/4 grant failures=%d/%d\n",colors,grants,cases);
    return !!(colors+grants);
}
