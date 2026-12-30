"""Exercise extracted Linux RM allocation paths and GEM pressure reports."""
from pathlib import Path
import subprocess as sp,sys,tempfile
root=Path(sys.argv[1])/'kernel-open'
def cut(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
def fn(s,a):
    i=s.index(a)
    return s[i:s.index('\n}',i)+2]
h=(root/'common/inc/nv-linux.h').read_text()
nv=(root/'nvidia/nv.c').read_text()
os=(root/'nvidia/os-interface.c').read_text()
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <limits.h>
#include <string.h>
#include <stdbool.h>
typedef unsigned char NvU8;
typedef unsigned long long NvU64;
typedef int NV_STATUS;
#define NV_API_CALL
#define NV_OK 0
#define NV_ERR_NO_MEMORY 1
#define NV_ERR_INVALID_ARGUMENT 2
#define NV_ERR_INVALID_PARAMETER 3
#define NV_ALIGN_UP(x,a) (((x)+(a)-1)&~((a)-1))
#define NV_MEMDBG_ADD(p,s)
#define NV_MEMDBG_REMOVE(p,s)
#define __GFP_DIRECT_RECLAIM 1
#define __GFP_ZERO 2
#define __GFP_NOWARN 4
#define __GFP_RETRY_MAYFAIL 8
#define __GFP_NORETRY 16
#define GFP_KERNEL 33
#define NV_GFP_KERNEL GFP_KERNEL
#define NV_GFP_ATOMIC 64
#define NV_MAY_SLEEP() sleepable
#define PAGE_SIZE 4096
#define PMD_SIZE 2097152
#define VMALLOC_ALLOCATION_SIZE_FLAG 1
static unsigned sleepable,fail,kind,gfp,kcalls,vcalls,freed;
static void *alloc(unsigned long n,unsigned flags,unsigned path){
    if(path==1){kcalls++;gfp=flags;}else vcalls++;
    if(fail & path)return NULL;
    kind=path;
    if(n>200000)n=32;
    return memset(malloc(n?n:1),flags&2?0:0xab,n);
}
#define kmalloc(n,f) alloc(n,f,1)
#define kzalloc(n,f) alloc(n,(f)|2,1)
#define nv_vmalloc(n,f) alloc(n,f,2)
#define kvzalloc(n,f) alloc(n,(f)|2,4)
#define nv_vfree(p,n) do{assert(kind==2);free(p);freed++;}while(0)
#define kvfree(p) do{assert(kind==4);free(p);freed++;}while(0)
#define kfree(p) do{free(p);freed++;}while(0)
#define nv_printf(...)
#define atomic64_set(p,x) (*(p)=x)
#define atomic64_read(p) (*(p))
#define os_get_current_process() 1
struct device;
typedef struct {unsigned num_pages,usage_count,pid;void *page_table;struct device *dev;} nv_alloc_t;
typedef struct {char x[32];} nvidia_pte_t;
''' + cut(h,'#define NV_MEM_TRACKING_PAD_SIZE','/* keep track of memory usage')+cut(h,'#define NV_KZALLOC(ptr','#define NV_ALLOC_PAGES_NODE')+fn(nv,'nv_alloc_t *nvos_create_alloc(')+fn(nv,'int nvos_free_alloc(')+fn(os,'NV_STATUS NV_API_CALL os_alloc_mem(')+fn(os,'void NV_API_CALL os_free_mem(')+r'''
int main(void){
    unsigned retry=0,dirty=0,table=0;
    unsigned sizes[]={0,1,4088,4089,4096,8184,8185,131064,131065,131072};
    for(sleepable=0;sleepable<2;sleepable++)for(fail=0;fail<4;fail++)
    for(unsigned i=0;i<10;i++){
        unsigned n=sizes[i],z=NV_ALIGN_UP(n+8,8),small=z<=KMALLOC_LIMIT;
        void *p=NULL;
        kcalls=vcalls=freed=0;
        unsigned rc=os_alloc_mem(&p,n);
        unsigned vm=sleepable && (!small || (fail&1));
        unsigned ok=(small && !(fail&1)) || (vm && !(fail&2));
        assert(rc==(ok?0:1) && !!p==ok && kcalls==small && vcalls==vm);
        if(small && !sleepable)assert((gfp&~2)==64);
        if(sleepable && small && z<=4096)assert((gfp&~2)==(33|8));
        if(sleepable && small && z>4096)retry+=!!(gfp&1);
        if(ok){
            assert(kind==(vm?2:1));
            for(unsigned j=0;j<n;j++)if(((NvU8*)p)[j]){dirty++;break;}
            os_free_mem(p);assert(freed==1);
        }
    }
    NvU64 counts[]={1,65535,65536,65537,67108864};
    for(fail=0;fail<2;fail++)for(unsigned i=0;i<5;i++){
        fail=fail?1:0;
        freed=0;
        nv_alloc_t *at=nvos_create_alloc(NULL,counts[i]);
        if(fail){assert(!at);continue;}
        assert(at && !*(NvU8*)at->page_table);
        table+=kind!=(i<2?4:2);
        at->usage_count=1;assert(nvos_free_alloc(at)==1 && !freed);
        at->usage_count=0;assert(!nvos_free_alloc(at) && freed==2);
    }
    fail=6;freed=0;assert(!nvos_create_alloc(NULL,65536) && freed==1);
    printf("limit=%u direct-reclaim eligible=%u nonzero=%u wrong table route=%u\n",KMALLOC_LIMIT,retry,dirty,table);
    return !!(retry||dirty||table);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    errors=0
    for cc in ('gcc','clang'):
        for limit in (8192,131072):
            exe=Path(tmp)/cc
            sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    f'-DKMALLOC_LIMIT={limit}','-x','c','-','-o',exe],input=code,text=True,check=True)
            rc=sp.run([exe]).returncode
            assert rc in (0,1)
            errors+=rc
    sys.exit(bool(errors))
