#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int NvBool, NVSurfaceDescriptor;
typedef unsigned NvU32;
typedef uint64_t NvU64;
enum { FALSE, TRUE, NVKMS_OUTPUT_TF_PQ=1, NVKMS_OLUT_FP_NORM_SCALE_DEFAULT=125 };
typedef struct { int output; } NVEvoLutDataRec;
typedef struct { int tf,postcompColorPassthrough; } NVDispHeadStateEvoRec;
typedef struct {
    struct { NVSurfaceDescriptor surfaceDesc; } planes[1];
    NVEvoLutDataRec *cpuAddress[1];
} *NVSurfaceEvoPtr;
typedef struct {
    struct { struct { void *pCurrSurface; int baseLutEnabled,outputLutEnabled; } lut; } headState[2];
} *NVDispEvoPtr;
typedef struct Dev *NVDevEvoPtr;
static void init(NVDevEvoPtr p) {}
static struct Hal { void (*InitDefaultLut)(NVDevEvoPtr); } hal={init};
struct Dev {
    struct Hal *hal;
    NvU32 numApiHeads,numHeads;
    void *pNvKmsOpenDev,*core;
    int fbConsoleSurfaceHandle;
    struct {
        NVSurfaceEvoPtr defaultLut;
        int notifierState;
        struct {
            NVSurfaceEvoPtr LUT[2];
            int waitForPreviousUpdate,curBaseLutEnabled,curOutputLutEnabled;
        } apiHead[2];
    } lut;
};
static int fail,allocated,live,restores,unregistered,hdr,sdr;
static NVSurfaceEvoPtr AllocLutSurfaceEvo(NVDevEvoPtr p)
{
    if(++allocated==fail) return NULL;
    live++;
    return calloc(1,sizeof(*p->lut.defaultLut));
}
#define ARRAY_LEN(x) (sizeof(x)/sizeof((x)[0]))
#define FOR_ALL_EVO_DISPLAYS(d,i,v) for(d=NULL;d;d=NULL)
#define nvCancelLutUpdateEvo(...)
#define nvRMSyncEvoChannel(...)
#define FreeLutSurfaceEvo(p,s) do { live--; free(s); } while(0)
#define nvkms_memset memset
#define nvInvalidateDefaultLut(...)
#define nvEvoRestoreConsole(...) restores++
#define nvEvoUnregisterSurface(...) unregistered++
#define SetupHDROutputLUT(...) hdr++
#define EvoSetupIdentityOutputLutC5(...) sdr++
/* DRIVER */

int main(void)
{
    int errors=0;
    struct Dev dev={.hal=&hal,.numApiHeads=2,.numHeads=2,.pNvKmsOpenDev=&dev};
    for(fail=0;fail<=5;fail++) {
        restores=unregistered=allocated=0;
        int ok=nvAllocLutSurfacesEvo(&dev);
        assert(ok==!fail && live==(ok?5:0));
        teardown(&dev);
        errors+=restores!=ok || unregistered!=1 || live;
    }
    fprintf(stderr,"console teardown failures=%d/6\n",errors);
    for(int mask=0;mask<32;mask++) {
        NVSurfaceDescriptor client=0,*surface=&client;
        NvU32 size=0,scale=0;
        NvU64 offset=0;
        NvBool disable=0,vss=0;
        NVDispHeadStateEvoRec head={!!(mask&1),!!(mask&2)};
        int enable=!!(mask&4),bypass=!!(mask&8),present=!!(mask&16);
        fail=0;
        if(present) assert(nvAllocLutSurfacesEvo(&dev));
        hdr=sdr=0;
        nvSetupOutputLUT5(&dev,&head,enable,bypass,&surface,&size,&offset,&disable,&scale,&vss);
        int off=bypass || head.postcompColorPassthrough || (!enable&&!present);
        int use_default=!off&&!enable;
        errors+=surface!=(off?NULL:enable?&client:&dev.lut.defaultLut->planes[0].surfaceDesc) ||
                hdr!=(use_default && head.tf) || sdr!=(use_default && !head.tf) ||
                disable!=(off || hdr);
        nvFreeLutSurfacesEvo(&dev);
        assert(!live);
    }
    printf("LUT failures=%d/38\n",errors);
    return !!errors;
}
