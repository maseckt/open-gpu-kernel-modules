#include <stdio.h>
#include <stdint.h>
typedef unsigned NvU32;
typedef uint8_t NvBool;
typedef int NV_STATUS;
typedef uint64_t NvU64;
enum { NV_OK=0, NV_FALSE=0, NVOS_STATUS_SUCCESS=0, FALSE=0, TRUE=1, NVKMS_MAIN_LAYER=0 };
struct NvKmsKapiNisoSurface { int hKmsHandle, mapped, hRmHandle; };
struct NvKmsKapiDevice { struct NvKmsKapiNisoSurface notifier; int hKmsDevice; };
struct NvKmsUnregisterSurfaceParams { struct { int deviceHandle, surfaceHandle; } request; };
static int unreg, unmap, freed, err, called;
#define nvkms_ioctl_from_kapi(...) (++unreg,1)
#define nvRmApiUnmapMemory(...) (++unmap,0)
#define nvRmApiFree(...) (++freed,0)
#define nvFreeUnixRmHandle(...)
#define nvKmsKapiLogDeviceDebug(...)
typedef struct { unsigned ceFaultMethodBufferSize; } OBJGPU;
static int kceGetFaultMethodBufferSize(OBJGPU *g, unsigned *s)
{
    *s = 32;
    return err;
}
typedef struct { int channelMask; } NVEvoIdleChannelState, *NVEvoChannelPtr;
typedef struct dev *NVDevEvoPtr;
struct hal {
    int (*IsChannelMethodPending)(NVDevEvoPtr, NVEvoChannelPtr, int, NvBool *);
    int (*ForceIdleSatelliteChannel)(NVDevEvoPtr, NVEvoIdleChannelState *);
};
struct dev { struct { NVEvoChannelPtr layer[1]; } head[1]; struct hal *hal; };
static int pending(NVDevEvoPtr v, NVEvoChannelPtr c, int i, NvBool *p)
{
    called++;
    *p = 0;
    return 1;
}
#define nvEvoLogDev(...)
#define nvExceedsTimeoutUSec(...) 0
#define nvkms_yield()
static unsigned irq;
#if defined(LEGACY_IRQ)
#define in_irq() (irq)
#else
#define in_hardirq() (irq)
#endif
/* DRIVER */

int main(void)
{
    int niso = 0, ce = 0, hardirq = 0;
    for (int i = 0; i < 8; i++) {
        struct NvKmsKapiDevice v = {{9,1,7},1};
        struct NvKmsKapiNisoSurface s = {i & 1, !!(i & 2), i & 4};
        unreg = unmap = freed = 0;
        nvKmsKapiFreeNisoSurface(&v, &s);
        int bad = s.hKmsHandle || s.mapped || s.hRmHandle ||
                  v.notifier.hKmsHandle != 9 || !v.notifier.mapped;
        nvKmsKapiFreeNisoSurface(&v, &s);
        nvKmsKapiFreeNisoSurface(&v, &v.notifier);
        niso += bad || unreg != 1+(i & 1) || unmap != 1+!!(i & 2) || freed != 1+!!(i & 4);
    }
    for (int i = 0; i < 4; i++) {
        OBJGPU g = {i & 1};
        err = i & 2;
        unsigned out = 99;
        int rc = gpuGetCeFaultMethodBufferSize_KERNEL(&g, &out);
        ce += rc != (i & 1 ? 0 : err) || out != (i & 1 ? 1 : err ? 99 : 32);
    }
    struct hal h = {pending, NULL};
    struct dev v = {.hal=&h};
    NvBool stop = 1;
    int idle = nvRMIdleBaseChannel(&v, 0, &stop) || stop || called;
    NVEvoIdleChannelState c = {1};
    v.head[0].layer[0] = &c;
    called = 0;
    stop = 1;
    idle += !nvRMIdleBaseChannel(&v, 0, &stop) || stop || called != 1;
    for (int shift = 16; shift <= 24; shift += 8) {
        for (unsigned level = 0; level < 16; level++) {
            irq = level << shift;
            hardirq += nv_in_hardirq() != (level != 0);
        }
    }
    printf("failures: NISO=%d/8 CE=%d/4 idle=%d/2 hardirq=%d/32\n",
           niso, ce, idle, hardirq);
    return niso || ce || idle || hardirq;
}
