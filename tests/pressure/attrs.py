"""Verify rejected map diagnostics against the HAL's own update flag decoding."""
import re,sys,tempfile,subprocess as sp
from pathlib import Path
tree=Path(sys.argv[1])/'src/nvidia'
s=(tree/'src/kernel/gpu/mem_mgr/arch/maxwell/virt_mem_allocator_gm107.c').read_text()
h=(tree/'generated/g_virt_mem_allocator_nvoc.h').read_text()
a=s.index('    priv = (flags & DMA_UPDATE_VASPACE_FLAGS_PRIV)')
b=s.index('    forceAccessCounterDisable =',a)
c=s.index('            if (status != NV_OK)',s.index('status = gvaspaceMap('))
d=s.index('#endif',c)
code=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef unsigned NvU32;
typedef unsigned long long NvU64;
#define NVBIT(i) (1U<<(i))
#define NV_MMU_PTE_PRIVILEGE_TRUE 1
#define NV_MMU_PTE_PRIVILEGE_FALSE 0
#define NV_MMU_PTE_READ_ONLY_TRUE 1
#define NV_MMU_PTE_READ_ONLY_FALSE 0
#define NV_MMU_PTE_LOCK_TRUE 1
#define NV_MMU_PTE_LOCK_FALSE 0
#define NV_OK 0
#define PORT_ATOMIC
#define portAtomicIncrementU32(p) (++*(p))
#define NV_PRINTF(l,...) assert(snprintf(buf,sizeof buf,__VA_ARGS__)<400)
'''+'\n'.join(re.findall(r'^#define DMA_UPDATE_VASPACE_FLAGS_\w+ +NVBIT\(\d+\).*',h,re.M))+r'''
int main(void){
    unsigned errors=0;
    for(unsigned i=0;i<34;i++){
        char buf[512]={0},expected[256];
        unsigned flags=(i&3)<<27 | ((i>>2)&3)<<30;
        unsigned status=i?31:0,priv,readOnly,tlbLock,writeDisable,readDisable;
        NvU64 vaLo=~0ULL-65535,vaHi=~0ULL,pageSize=65536;
        struct {unsigned vasUniqueId;} vas={~0U},*pVAS=&vas;
        struct {unsigned version;} fmt={i&16?3:2},*pFmt=&fmt;
        struct {struct {unsigned kind;} comprInfo; unsigned kindNoCompr,bCompr,aperture;} mapIter={{0xab},0xcd,i&1,2};
        struct {unsigned bRemap;} mapFlags={0};
'''+s[a:b]+s[c:d]+r'''
        if(!i || i>32){assert(!buf[0]);continue;}
        snprintf(expected,sizeof expected,"update=%x fmt=%u ro=%u priv=%u noRead=%u noWrite=%u kind=ab plain=cd compr=%u aperture=2 remap=0",
                 flags,i&16?3:2,i&1,(i>>1)&1,(i>>2)&1,(i>>3)&1,i&1);
        errors+=!strstr(buf,expected);
    }
    printf("VA attribute failures %u/32\n",errors);
    return !!errors;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ['gcc','clang']:
        exe=Path(tmp)/cc
        sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-Werror=format','-x','c','-','-o',exe],input=code,text=True,check=True)
        assert sp.run([exe]).returncode==int('--base' in sys.argv)
