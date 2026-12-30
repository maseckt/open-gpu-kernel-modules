"""Use the actual NVIDIA public ABI with extracted trace helpers and formatter."""
import re
import shlex
import subprocess as sp
import tempfile
from pathlib import Path
from history import analyze

root = Path(__file__).resolve().parent
rm = root.parent.parent/'src/nvidia'
overlay = root.parent.parent/'kernel-open/nvidia'
header = (overlay/'nv-tracepoint.h').read_text()
src = (overlay/'nv.c').read_text()
sample = header[header.index('struct nv_va_sample {'):].split('};',1)[0]+'};'
formatter = header.split('TP_printk(',1)[1].split(')\n);',1)[0].replace('__entry->sample.', 's->')
helpers = src.split('static atomic64_t nv_va_sequence',1)[1].split('#endif',1)[0]
code = r'''
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include "nvos.h"
#include "nv_escape.h"
typedef unsigned int u32;
typedef unsigned long long u64;
struct { int pid,tgid; } task={11,10};
#define current (&task)
static int enabled;
#define trace_nvidia_va_enabled() enabled
#define atomic64_inc_return(p) (++*(p))
#define ktime_get_ns() (nv_va_sequence * 1000)
static unsigned long long nv_va_sequence;
''' + sample + '''
static void trace_nvidia_va(const struct nv_va_sample *s) {
    printf("nvidia_va: "); printf('''+formatter+r'''); puts("");
}
static unsigned long long ignored''' + helpers.replace(' = ATOMIC64_INIT(0);',';') + r'''
int main(void) {
    NVOS46_PARAMETERS m={.hClient=1,.hDevice=2,.hDma=7,.hMemory=4,
        .offset=0x100000001ull,.length=0x200000002ull,.dmaOffset=0};
    NVOS47_PARAMETERS u={.hClient=1,.hDevice=2,.hDma=3,.hMemory=4,
        .dmaOffset=0x400000010ull,.status=NV_ERR_OBJECT_NOT_FOUND};
    NVOS00_PARAMETERS f={.hRoot=1,.hObjectParent=2,.hObjectOld=7};
    struct nv_va_sample s;
    assert(!nv_va_begin(&s,NV_ESC_RM_MAP_MEMORY_DMA,sizeof(m),(u32*)&m));
    enabled=1;
    for (int k=0;k<256;k++) for (int n=0;n<=65;n++) {
        if ((k==0x57&&n==64)||(k==0x58&&n==48)||(k==0x29&&n==16)) continue;
        assert(!nv_va_begin(&s,k,n,NULL));
    }
#define BEGIN(cmd,x) assert(nv_va_begin(&s,NV_ESC_RM_##cmd,sizeof(x),(u32*)&x))
#define END(x) nv_va_end(&s,(u32*)&x,NV_OK)
    BEGIN(MAP_MEMORY_DMA,m); m.dmaOffset=u.dmaOffset; END(m);
    BEGIN(FREE,f); END(f);
    m.hDma=3; m.dmaOffset=0;
    BEGIN(MAP_MEMORY_DMA,m); m.dmaOffset=0x100000000ull; END(m);
    BEGIN(UNMAP_MEMORY_DMA,u); END(u);
    m.flags=0x40000208; m.flags2=0x123; m.kindOverride=0x456;
    BEGIN(MAP_MEMORY_DMA,m); m.status=NV_ERR_INVALID_ARGUMENT; END(m);
    return 0;
}
'''
make = (rm/'Makefile').read_text().replace('$(SRC_COMMON)','../common').replace('$(MBEDTLS_VERSION)','3.6.2')
flags = shlex.split(' '.join(re.findall(r'^CFLAGS \+= (-I .*)',make,re.M)))
with tempfile.TemporaryDirectory() as tmp:
    for cc in ('gcc','clang'):
        exe = Path(tmp)/cc
        sp.run([cc,*flags,'-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-fno-strict-aliasing','-Werror=format','-x','c','-','-o',exe],
               cwd=rm,input=code.encode(),check=True)
        lines = sp.check_output([exe],text=True).splitlines()
        row, = analyze(lines)
        assert row['temporary'] and row['transition'] and row['result']=='refused_1f'
        assert (row['offset'],row['size'],row['new_flags2'],row['new_kind'])==(0x100000001,0x200000002,0x123,0x456)
        print(cc, 'wire -> trace -> history OK')
