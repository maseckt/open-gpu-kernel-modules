"""Replay a burst within a single rate limit interval; use the actual ioctl."""
from pathlib import Path
import subprocess as sp,sys,tempfile
tree=Path(sys.argv[1])
src=(tree/'kernel-open/nvidia-drm/nvidia-drm-gem-nvkms-memory.c').read_text()
a=src.index('int nv_drm_gem_alloc_nvkms_memory_ioctl(')
fn=src[a:src.index('\n}',a)+2]
code=(tree/'tests/kakra/pressure.c').read_text().split('/* DRIVER */')[0]+r'''
#undef NV_DRM_DEV_LOG_INFO
#undef NV_DRM_DEV_LOG_ERR
#undef DEFINE_RATELIMIT_STATE
#undef __ratelimit
static unsigned info,err;
#define NV_DRM_DEV_LOG_INFO(...) info++
#define NV_DRM_DEV_LOG_ERR(...) err++
#define DEFINE_RATELIMIT_STATE(n,t,b) int n=b
#define __ratelimit(n) ((*(n))-->0)
'''+fn+r'''
int main(void){
    struct drm_device dev={true};
    struct drm_nvidia_gem_alloc_nvkms_memory_params p={.memory_size=8192,.flags=1};
    for(int i=0;i<600;i++){
        calls=0;
        bits=i<300?2:0;
        assert(nv_drm_gem_alloc_nvkms_memory_ioctl(&dev,&p,NULL)==(bits?0:-EINVAL));
        assert(calls==2);
    }
    assert(attempts==600 && ok==300 && failed==300 && handles==300);
    printf("600 fallbacks, 300 final failures, INFO=%u ERR=%u\n",info,err);
    return info!=5||err!=5;
}
'''
with tempfile.TemporaryDirectory() as d:
    for cc in ('gcc','clang'):
        e=Path(d)/cc
        sp.run([cc,'-DNV_PRESSURE_COUNTERS=1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c','-','-o',e],input=code,text=True,check=True)
        assert sp.run([e]).returncode==0
