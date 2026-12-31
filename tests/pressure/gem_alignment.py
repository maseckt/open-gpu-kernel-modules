"""Replay the actual GEM size gate and KAPI entry count."""
from pathlib import Path
import subprocess as sp,sys,tempfile
t=Path(sys.argv[1])
s=(t/'kernel-open/nvidia-drm/nvidia-drm-gem-nvkms-memory.c').read_text()
a=s.index('int nv_drm_gem_alloc_nvkms_memory_ioctl(')
b=s.index('    if ((size % PAGE_SIZE)')
c=(t/'tests/kakra/pressure.c').read_text().split('/* DRIVER */')[0]
c+=r'''
#undef __nv_drm_nvkms_gem_obj_init
#undef nv_drm_calloc
#define nv_drm_calloc(...) (oom?NULL:&obj)
static int oom;
static int init(NvU64 size){
'''+s[b:s.index('    mutex_init',b)]+'''
    return 0;
}
#define __nv_drm_nvkms_gem_obj_init(d,o,m,z) init(z)
'''+s[a:s.index('\n}',a)+2]+r'''
int main(void){
    unsigned n=0,extra=0;
    NvU64 z[]={1,4095,4097,8191,8193,~0ULL,4096,8192};
    for(oom=0;oom<2;oom++)for(int f=0;f<2;f++)
    for(int v=0;v<2;v++)for(bits=0;bits<4;bits++)for(int i=0;i<8;i++){
        struct drm_device dev={v};
        struct drm_nvidia_gem_alloc_nvkms_memory_params p={.flags=f,.memory_size=z[i]};
        calls=0;
        int rc=nv_drm_gem_alloc_nvkms_memory_ioctl(&dev,&p,NULL);
        assert(rc==(oom?-ENOMEM:i<6||!((bits&1)||(f&&(bits&2)))?-EINVAL:0));
        if(i<6&&!oom){extra+=calls;n++;}
        else assert(calls==(oom?0:1+(f&&!(bits&1))));
    }
    printf("invalid sizes=%u unnecessary KAPI calls=%u\n",n,extra);
    return !!extra;
}
'''
with tempfile.TemporaryDirectory() as d:
    for cc in ('gcc','clang'):
        e=Path(d)/cc
        sp.run([cc,'-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c','-','-o',e],input=c,text=True,check=True)
        assert sp.run([e]).returncode==0
