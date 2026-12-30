"""Verify optional GEM evidence without altering allocation decisions."""
import sys,tempfile,subprocess as sp
from pathlib import Path
tree=Path(sys.argv[1])
ko=tree/'kernel-open/nvidia-drm'
src=(ko/'nvidia-drm-gem-nvkms-memory.c').read_text()
drv=(ko/'nvidia-drm-drv.c').read_text()
assert 'filep->driver_priv = (void *)atomic64_inc_return(&id);' in drv
start=src.index('int nv_drm_gem_alloc_nvkms_memory_ioctl(')
fn=src[start:src.index('\n}',start)+2]
test=(tree/'tests/kakra/pressure.c').read_text()
code=test.split('/* DRIVER */')[0].replace('int dummy; };','void *driver_priv; };').replace(
    'bool hasVideoMemory;','bool hasVideoMemory; int gem_nvkms_free_count;').replace(
    'return (bits & (1 << calls++)) ? &mem : NULL;',
    'if(bits & (1 << calls++)){*p->compressible=0;return &mem;}return NULL;')
code+=r'''
#include <string.h>
typedef int atomic_t;
typedef unsigned long long u64;
static struct {int pid,tgid;} thread={12,13},*current=&thread;
#define atomic_read(p) (*(p))
#define atomic_inc_return(p) (++*(p))
static char msg[512];
#undef NV_DRM_DEV_LOG_INFO
#define NV_DRM_DEV_LOG_INFO(d,f,...) do{if(strstr(f,"GEM allocation:"))snprintf(msg,sizeof(msg),f,##__VA_ARGS__);}while(0)
''' +fn+r'''
int main(void){
    unsigned missing=0;
    for(unsigned flags=0;flags<2;flags++)
    for(unsigned block=0;block<2;block++)
    for(unsigned comp=0;comp<2;comp++)
    for(bits=0;bits<16;bits++){
        struct drm_device dev={.hasVideoMemory=true,.gem_nvkms_free_count=19};
        struct drm_file file={.driver_priv=(void*)37};
        struct drm_nvidia_gem_alloc_nvkms_memory_params req={
            .flags=flags,.block_linear=block,.compressible=comp,.memory_size=8192};
        msg[0]=0;calls=attempts=ok=failed=handles=0;
        int rc=nv_drm_gem_alloc_nvkms_memory_ioctl(&dev,&req,&file);
        unsigned fallback=flags && !(bits&1),success=(bits&1)||(fallback&&(bits&2));
        assert(calls==1+fallback && req.compressible==(success?0:comp));
        assert(rc==(!success?-EINVAL:bits&4?-3:bits&8?-4:0));
        assert(attempts==(NV_PRESSURE_COUNTERS && fallback));
        assert(handles==(attempts && !rc));
        if(NV_KMS_PRESSURE_TRACE && !(bits&1)){
            char needle[128];
            snprintf(needle,sizeof needle,"file=37 frees=19 requested=%u returned=%u rc=%d",comp,req.compressible,rc);
            missing+=!strstr(msg,needle);
        }else assert(!msg[0]);
    }
    printf("128 decisions OK, incomplete reports=%u\n",missing);
    return !!missing;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    errors=0
    for cc in ('gcc','clang'):
        for trace in (0,1):
            for counters in (0,1):
                exe=Path(tmp)/cc
                sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        '-Werror=format',f'-DNV_KMS_PRESSURE_TRACE={trace}',f'-DNV_PRESSURE_COUNTERS={counters}',
                        '-x','c','-','-o',exe],input=code,text=True,check=True)
                rc=sp.run([exe]).returncode
                assert rc in (0,1)
                errors+=rc
    sys.exit(bool(errors))
