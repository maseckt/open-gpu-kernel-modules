"""Replay the DMA reject logger against synthetic DMA and RS lookup results."""
from pathlib import Path
import subprocess as sp, tempfile,sys
root=Path(sys.argv[1]).resolve()
src=(root/'src/nvidia/src/kernel/gpu/mem_mgr/dma.c').read_text()
body=src[src.index('            NODE *pExisting = NULL;',src.index('const NvU64 requestedVa')):]
body=body[:body.index('\n        }\n    }\n#endif')]
code=r'''
#include <stdio.h>
#include <string.h>
#include <assert.h>
typedef unsigned NvU32,NvBool;
typedef unsigned long long NvU64;
typedef struct {NvU64 DmaOffset; NvU32 Flags,Flags2,pMemDesc;
 struct {unsigned serial,splits,unmaps; NvU64 originOffset,originLength;} trace;} CLI_DMA_MAPPING_INFO;
typedef struct {CLI_DMA_MAPPING_INFO *Data; NvU64 keyStart,keyEnd;} NODE;
typedef struct {NvU64 dmaOffset,size; void *pMappableRef;} RsInterMapping;
typedef int RsInterMappingMap;
typedef struct {void *pResourceRef,*pContextRef;} CALL_CONTEXT;
static char logbuf[2][1024]; static int n;
#define NV_PRINTF(l,...) do { assert(n<2); snprintf(logbuf[n++],1024,__VA_ARGS__); }while(0)
#define NV_OK 0
#define btreeSearch(a,b,c) (hitMode?(*(b)=&node,0):1)
#define resservGetTlsCallContext() (mode?&call:NULL)
#define RES_GET_REF(a) (a)
#define RES_GET_CLIENT_HANDLE(a) (~0U)
#define RES_GET_PARENT_HANDLE(a) (~0U)
#define RES_GET_HANDLE(a) (~0U)
#define mapFind(a,b) (mode==1?NULL:&treeObj)
#define mapFindLEQ(a,b) (&rsObj)
#define memdescGetAddressSpace(a) (a)
int main(void){
 unsigned failed=0,total=0;
 for(int mode=0;mode<5;mode++)for(int hitMode=0;hitMode<2;hitMode++)
 for(int ref=0;ref<2;ref++)for(int variant=0;variant<5;variant++){
    int treeObj; void *pVirtualMemory=&treeObj,*pMemory=&mode;
    CALL_CONTEXT call={pVirtualMemory,pMemory};
    NvU64 requestedVa=0x100000000ULL,baseVirtAddr=0;
    struct {unsigned vasUniqueId;} vas={3},*pVAS=&vas;
    unsigned status=1;
    CLI_DMA_MAPPING_INFO cur={.Flags=0x41,.Flags2=2,.pMemDesc=3,.trace.originLength=0x1000000};
    CLI_DMA_MAPPING_INFO prior=cur,*pDmaMappingInfo=&cur;
    unsigned diffs[]={0,1,1u<<29,3u<<20,0};
    prior.Flags^=diffs[variant];prior.Flags2^=variant==4?0x80000000u:0;
    unsigned dmaAllocMapFlag=cur.Flags|(1u<<29),dmaAllocMapFlag2=cur.Flags2;
    NODE node={&prior,requestedVa,requestedVa+0xffffff};
    RsInterMapping rsObj={requestedVa-(mode==3?4096:0),mode==2?0:0x1000000,ref?pMemory:NULL};
    n=0;
''' + body + r'''
    char expected[256];
    snprintf(expected,sizeof expected,"rs=%u sameRef=%u sameFlags=%u rsBase=%llx rsLen=%llx xorFlags=%x xorFlags2=%x targetAS=3",
        mode,mode>=3 && ref,hitMode && !variant,mode>=3?rsObj.dmaOffset:0ULL,mode>=3?rsObj.size:0ULL,
        hitMode?diffs[variant]:0,hitMode && variant==4?0x80000000u:0);
    failed+=n!=2 || !strstr(logbuf[0],expected) || !strstr(logbuf[1],"halFlags=20000041 halFlags2=2");
    total++;
 }
 printf("DMA reject failures %u/%u\n",failed,total);
 return !!failed;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ['gcc','clang']:
        exe=Path(tmp)/cc
        sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-Werror=format','-x','c','-','-o',exe],text=True,input=code,check=True)
        assert sp.run([exe]).returncode==int('--baseline' in sys.argv)
