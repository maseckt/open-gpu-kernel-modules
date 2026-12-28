"""Exercise unmap parameter construction and forwarding without a GPU."""
from pathlib import Path
import re, subprocess, sys, tempfile

root = Path(sys.argv[1]) / "src"
src = root / "nvidia/src"
rs = src / "libraries/resserv/src"
client = (rs/"rs_client.c").read_text()
server = (rs/"rs_server.c").read_text()
api = (src/"kernel/rmapi/mapping.c").read_text()
rm = (src/"kernel/rmapi/client.c").read_text()
gm = (src/"kernel/gpu/mem_mgr/arch/maxwell/virt_mem_allocator_gm107.c").read_text()
header = (root/"common/sdk/nvidia/inc/nvos.h").read_text()

def block(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]

def constant(name):
    return re.search(r"^#define +NVOS"+name+r"\s+(\S+)", header, re.M)[1]

for fn in ("_clientUnmapInterMappings", "_clientUnmapInterBackRefMappings"):
    assert "_unmapInterMapping(" in block(client, "\n"+fn+"\n", "\n}")
assert "pParams->flags" not in block(server,"\nserverInterUnmapMapping\n","\nserverInterUnmap\n")
assert "pDmaMappingInfoUnmap, pParams->flags);" in (src/"kernel/mem_mgr/virtual_mem.c").read_text()
assert "pDmaMappingInfo->pMemDesc, flags, &mapInfo);" in (src/"kernel/gpu/mem_mgr/dma.c").read_text()
assert constant("47_FLAGS_DEFER_TLB_INVALIDATION") == "0:0"
assert constant("46_FLAGS_DEFER_TLB_INVALIDATION") == "31:31"
access = [constant("46_FLAGS_ACCESS_"+s) for s in ("READ_WRITE","READ_ONLY","WRITE_ONLY")]
code = r'''
#include <stdio.h>
#include <string.h>
#include <assert.h>
typedef struct P {
 unsigned flags, size, length, hClient, hMapper, hDevice, hResource, hDma,
          dmaOffset, hMappable, hMemory, pMemDesc, pSecInfo;
 struct P *pContextRef, *pLockInfo;
 int *pbRetained;
} P;
#define portMemSet memset
#define DMA_DEFER_TLB_INVALIDATE 1
#define DMA_TLB_INVALIDATE 0
#define DRF_VAL(n,f,k,v) ((v)&1u)
static int check(P *pParams, unsigned want) {
 P unmapFromParams={0};
''' + block(rm,"unmapFromParams.pMemDesc  =", "unmapFromParams.pGpu") + '''
 unsigned flags=unmapFromParams.flags;
 int deferInvalidate;
''' + block(gm,"deferInvalidate = DRF_VAL(OS47", ";") + r''';
 return (flags!=want) + 256*(deferInvalidate!=(want&1u));
}
static int run(unsigned input,int path,unsigned size){
 P in={.flags=input,.size=size,.length=4096,.pContextRef=&in};
 P *pClient=&in,*pMapperRef=&in,*pMapping=&in,*pParams=&in,*pParms=&in;
 P *pLockInfo=NULL;
 unsigned pSecInfo=0;
 unsigned want=(RS_STANDALONE || path==2)?input:0;
 if(path==0){
 P params,lockInfo;
''' + block(client[client.index("\n_unmapInterMapping\n"):],"portMemSet(&params,", "lockInfo.pClient =") + '''
 assert(params.size==0);
 return check(&params,want);
 }
 if(path==1){
 P unmapParams;
''' + block(server,"portMemSet(&unmapParams, 0, sizeof(unmapParams));","unmapParams.pSecInfo = pParams->pSecInfo;") + '''
 assert(unmapParams.size==4096);
 return check(&unmapParams,want);
 }
 P params;
''' + block(api[api.index("RS_INTER_UNMAP_PARAMS params;"):],"portMemSet(&params,", "portMemSet(&private,") + '''
 assert(params.size==size);
 return check(&params,want);
}
int main(void){
 unsigned access[]={''' + ",".join(access) + r'''};
 int bad[3]={0};
 for(int i=0;i<3;i++)for(unsigned d=0;d<2;d++)
  for(int path=0;path<2;path++)bad[path]+=run(access[i]|(d<<31),path,0);
 for(int d=0;d<2;d++)for(int s=0;s<2;s++)bad[2]+=run(d,2,s*4096);
 printf("standalone=%d mismatches: auto %d/6 rollback %d/6 explicit %d/4\n",
        RS_STANDALONE,bad[0]%256,bad[1]%256,bad[2]%256);
 printf("wrong defer decisions: auto %d rollback %d explicit %d\n",bad[0]/256,bad[1]/256,bad[2]/256);
 return !!(bad[0]+bad[1]+bad[2]);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    failed=False
    for cc in ("gcc","clang"):
        print(cc,flush=True)
        for mode in (0,1):
            exe=Path(tmp)/cc
            subprocess.run([cc,"-std=c17","-fsanitize=address,undefined","-fno-sanitize-recover=all",
                            f"-DRS_STANDALONE={mode}","-x","c","-","-o",exe],input=code,text=True,check=True)
            failed |= subprocess.run([exe]).returncode != 0
    sys.exit(failed)
