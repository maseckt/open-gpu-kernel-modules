"""Host regression for virtmemUnmapFrom_IMPL. No device or kernel calls."""
from pathlib import Path
import subprocess, sys, tempfile

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
base = root/'src/nvidia'
def section(name, first, last):
    text=(base/name).read_text()
    start=text.index(first)
    return text[start:text.index(last,start)]

node=section('inc/libraries/containers/btree.h','typedef struct NODE','NV_STATUS btreeEnumStart')
tree=section('src/libraries/containers/btree/btree.c','static void _rotateLeft','NV_STATUS\nbtreeEnumStart')
mapping=section('src/kernel/rmapi/mapping_list.c','NV_STATUS\nintermapPrepareDmaNode','/*!\n * @brief Lookup mapping info in VA space')
vm='src/kernel/mem_mgr/virtual_mem.c'
locals_=section(vm,'CLI_DMA_MAPPING_INFO *pDmaMappingInfoLeft = NULL;', '    if (hMemory != NV01_NULL_OBJECT)')
body=section(vm,'    if (dmaOffset > pDmaMappingInfo->DmaOffset)\n','    // vGPU:')
vas='src/kernel/mem_mgr/gpu_vaspace.c'
insert=section(vas,'static NV_STATUS\n_gvaspaceMappingInsert\n(\n    OBJGVASPACE        *pGVAS,','/*\n *  @brief Override')
insert=insert[insert.rindex('static NV_STATUS\n_gvaspaceMappingInsert'):]
remove=section(vas,'static NV_STATUS\n_gvaspaceMappingRemove','/*!\n * Returns if the RM va space is restricted')
remove=remove[remove.rindex('static NV_STATUS\n_gvaspaceMappingRemove'):]
code=r'''
#include <assert.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t NvU64;
typedef unsigned NvU32;
typedef int NvBool,NV_STATUS,RsClient,OBJGPU;
enum { NV_OK=0,NV_TRUE=1,NV_FALSE=0,NV_ERR_INVALID_ARGUMENT=2,NV_ERR_INVALID_POINTER,
 NV_ERR_INSERT_DUPLICATE_NAME,NV_ERR_OBJECT_NOT_FOUND,NV_ERR_INSUFFICIENT_RESOURCES,NV_ERR_INVALID_STATE };
#define NV_ASSERT assert
#define NV_ASSERT_OK(x) assert((x)==NV_OK)
#define NV_ASSERT_CHECKED assert
#define VALIDATE_NODE(x) ((void)0)
#define VALIDATE_TREE(x) ((void)0)
#define NV_ASSERT_OR_RETURN(x,y) do{if(!(x))return y;}while(0)
#define NV_CHECK_OR_RETURN(l,x,y) NV_ASSERT_OR_RETURN(x,y)
#define NV_ASSERT_OK_OR_RETURN(x) do{int rc=(x);if(rc)return rc;}while(0)
#define NV_ASSERT_OK_OR_GOTO(s,x,label) do{s=(x);if(s)goto label;}while(0)
#define NV_PRINTF(...) ((void)0)
#define PORT_ATOMIC
#define portAtomicIncrementU32(p) (++*(p))
#define DBG_BREAKPOINT() ((void)0)
''' + node + tree + r'''
typedef struct {NvU64 Size; OBJGPU *pGpu;} Desc;
typedef struct {Desc *pMemDesc;NvU64 DmaOffset,mapPageSize;int Flags,Flags2,bP2P,addressTranslation,aperture,bNeedL2InvalidateAtUnmap;
#if NV_RM_PRESSURE_TRACE
 struct {uintptr_t ownerToken; unsigned serial,splits,unmaps;} trace;
#endif
} CLI_DMA_MAPPING_INFO,*PCLI_DMA_MAPPING_INFO;
typedef struct {PNODE DevMemoryTable;} Device;
typedef struct {Device *pDevice;int bReserveVaOnAlloc,bRpcAlloc;PNODE pDmaMappingList; NODE devMemoryTableNode;} VirtualMemory;
static int nth,failAt,calls,dmaFail;
static OBJGPU gpu;
#define staticCast(p,t) (p)
#define FLD_TEST_DRF(n,f,key,value,x) ((key)==(value))
#define _DMA_UNICAST_REUSE_ALLOC 0
#define _FALSE 0
#define _KERNEL_MAPPING 0
#define _ENABLE 1
#define _P2P_ENABLE 0
#define _NONE 0
#define _PAGE_SIZE 0
#define _4KB 0
#define IS_VIRTUAL_WITH_SRIOV(x) 0
#define RMCFG_FEATURE_PLATFORM_MODS 0
#define RM_PAGE_SIZE 4096ULL
static NvU64 alignmentOverride=RM_PAGE_SIZE;
#define memdescGetPageSize(d,t) alignmentOverride
#define RM_ALIGN_DOWN(x,a) ((x)&~((a)-1))
#define RM_ALIGN_UP(x,a) RM_ALIGN_DOWN((x)+(a)-1,a)
#define portMemAllocNonPaged(n) (++nth==failAt?NULL:malloc(n))
#define portMemFree free
#define portMemSet memset
#define RES_GET_HANDLE(p) 1
void intermapFreeDmaMapping(PCLI_DMA_MAPPING_INFO);
''' + mapping + r'''
#define intermapCreateDmaMapping(c,v,p,a,b) ((*(p)=calloc(1,sizeof(**(p))))?0:2)
static int sub(Desc **d,NvU64 n){*d=malloc(sizeof(Desc));**d=(Desc){n,&gpu};return 0;}
#define memdescCreateSubMem(p,d,g,o,n) sub(p,n)
#define memdescFree(p) ((void)0)
#define memdescDestroy free
#define gpuIsSplitVasManagementServerClientRmEnabled(p) 0
static int observe(VirtualMemory *v,CLI_DMA_MAPPING_INFO *old){
 calls++;
 assert(v->pDevice->DevMemoryTable==&v->devMemoryTableNode);
 for(int i=2;i<6;i++){
  PNODE n=NULL;
  assert(!btreeSearch(i*RM_PAGE_SIZE,&n,v->pDmaMappingList));
  assert(n->Data==old && n->keyStart==2*RM_PAGE_SIZE && n->keyEnd==6*RM_PAGE_SIZE-1);
 }
 return dmaFail;
}
#if NV_RM_PRESSURE_TRACE
#define dmaFreeMap(g,d,v,m,u,f) (assert((u)->trace.ownerToken == old->trace.ownerToken && (u)->trace.serial == old->trace.serial),observe(m,old))
#else
#define dmaFreeMap(g,d,v,m,u,f) observe(m,old)
#endif
#define memdescGetAddressSpace(d) 0
#define ADDR_FBMEM 1
#define memdescUnmapIommu(...) ((void)0)
static int unmap(VirtualMemory *pVirtualMemory,CLI_DMA_MAPPING_INFO *old,NvU64 dmaOffset,NvU64 unmapSize){
 int status=0,bIsIndirectPeer=0,retained=0,bPartialUnmap=unmapSize!=4*RM_PAGE_SIZE;
 VirtualMemory *pMemory=pVirtualMemory;RsClient *pClient=NULL;
 struct {int *pbRetained;} params={&retained},*pParams=&params;
''' + locals_ + r'''
 pDmaMappingInfo=old;
''' + body + r'''
 if((dmaFail && calls)||failAt||alignmentOverride!=RM_PAGE_SIZE)assert(retained);
 return status;
}
static CLI_DMA_MAPPING_INFO *add(VirtualMemory *v,int page,int size){
 CLI_DMA_MAPPING_INFO *p=calloc(1,sizeof(*p));p->DmaOffset=page*RM_PAGE_SIZE;
 sub(&p->pMemDesc,size*RM_PAGE_SIZE);p->mapPageSize=RM_PAGE_SIZE;
 assert(!intermapRegisterDmaMapping(NULL,v,p,p->DmaOffset));return p;
}
static int run(int lo,int hi,int fail,int dma,int neighbors){
 Device d={0};VirtualMemory v={.pDevice=&d,.bReserveVaOnAlloc=1};
 failAt=0;
 CLI_DMA_MAPPING_INFO *old=add(&v,2,4);
#if NV_RM_PRESSURE_TRACE
 old->trace.ownerToken=1234;old->trace.serial=17;old->trace.splits=3;
#endif
 if(neighbors){add(&v,1,1);add(&v,6,1);}
 nth=calls=0;failAt=fail;dmaFail=dma;
 int rc=unmap(&v,old,lo*RM_PAGE_SIZE,(hi-lo)*RM_PAGE_SIZE);
 int bad=(rc!=(fail?NV_ERR_INSUFFICIENT_RESOURCES:dma))||calls!=(!fail);
 for(int i=1;i<=6;i++){
  PNODE n=NULL;int hit=!btreeSearch(i*RM_PAGE_SIZE,&n,v.pDmaMappingList);
  int want=(i==1||i==6)?neighbors:(fail||dma||i<lo||i>=hi);
  if(hit!=want){bad=1;continue;}
  if(hit){
   CLI_DMA_MAPPING_INFO *p=n->Data;
   assert(p->DmaOffset==n->keyStart && p->pMemDesc->Size==n->keyEnd-n->keyStart+1);
   if((fail||dma)&&i>=2&&i<6&&p!=old)bad=1;
#if NV_RM_PRESSURE_TRACE
   if(i>=2&&i<6){
    assert(p->trace.ownerToken==1234 && p->trace.serial==17);
    assert(p->trace.splits==((fail||dma)?3:4));
   }else assert(!p->trace.ownerToken);
#endif
  }
 }
 assert(d.DevMemoryTable==(v.pDmaMappingList?&v.devMemoryTableNode:NULL));
 if(bad)fprintf(stderr,"[%d,%d) allocation failure=%d dma=%d neighbors=%d calls=%d status=%d\n",lo,hi,fail,dma,neighbors,calls,rc);
 while(v.pDmaMappingList){
  CLI_DMA_MAPPING_INFO *p=v.pDmaMappingList->Data;free(p->pMemDesc);
  assert(!intermapDelDmaMapping(NULL,&v,p->DmaOffset));
 }
 assert(!d.DevMemoryTable);return bad;
}
typedef struct {int bRemap;} VAS_MAP_FLAGS;
typedef struct {OBJGPU *pGpu;} OBJGVASPACE,OBJVASPACE;
typedef struct {PNODE pMapTree;} GVAS_BLOCK;
#define NV_ERR_NO_MEMORY 10
#define NV_ASSERT_OR_GOTO(x,label) do{if(!(x))goto label;}while(0)
''' + insert + remove + r'''
static void checkVAS(int failure){
 OBJGVASPACE vas={&gpu};GVAS_BLOCK b={0};VAS_MAP_FLAGS flags={0};
 failAt=0;
 assert(!_gvaspaceMappingInsert(&vas,&gpu,&b,0,16383,flags));
 PNODE orig=b.pMapTree;
 failAt=failure;nth=0;
 int rc=_gvaspaceMappingRemove(&vas,&gpu,&b,4096,12287);
 assert(rc==(failure?NV_ERR_NO_MEMORY:NV_OK));
 if(failure){
  assert(b.pMapTree==orig && orig->keyStart==0 && orig->keyEnd==16383);
  assert(!orig->left&&!orig->right);
  assert(!_gvaspaceMappingRemove(&vas,&gpu,&b,0,16383));
 }else{
  assert(!_gvaspaceMappingRemove(&vas,&gpu,&b,0,4095));
  assert(!_gvaspaceMappingRemove(&vas,&gpu,&b,12288,16383));
 }
 assert(!b.pMapTree);
}
static void check_registration_cleanup(void){
 Device d={0};VirtualMemory v={.pDevice=&d,.bReserveVaOnAlloc=1};
 NODE occupied={.keyStart=1,.keyEnd=1};
 Desc desc={RM_PAGE_SIZE,&gpu};
 CLI_DMA_MAPPING_INFO pending={.pMemDesc=&desc,.DmaOffset=RM_PAGE_SIZE};
 failAt=0;
 assert(!btreeInsert(&occupied,&d.DevMemoryTable));
 assert(intermapRegisterDmaMapping(NULL,&v,&pending,pending.DmaOffset)==NV_ERR_INSERT_DUPLICATE_NAME);
 assert(d.DevMemoryTable==&occupied && !v.pDmaMappingList);
 assert(!btreeUnlink(&occupied,&d.DevMemoryTable));
 CLI_DMA_MAPPING_INFO *existing=add(&v,1,1);
 assert(intermapRegisterDmaMapping(NULL,&v,&pending,pending.DmaOffset)==NV_ERR_INSERT_DUPLICATE_NAME);
 assert(d.DevMemoryTable==&v.devMemoryTableNode && v.pDmaMappingList->Data==existing);
 free(existing->pMemDesc);
 assert(!intermapDelDmaMapping(NULL,&v,existing->DmaOffset));
 assert(!d.DevMemoryTable && !v.pDmaMappingList);
}
static void check_aligned_overlap(int lo,int hi){
 Device d={0};VirtualMemory v={.pDevice=&d,.bReserveVaOnAlloc=1};
 failAt=calls=dmaFail=0;
 CLI_DMA_MAPPING_INFO *old=add(&v,2,4);
 PNODE original=v.pDmaMappingList;
 alignmentOverride=2*RM_PAGE_SIZE;
 assert(unmap(&v,old,lo*RM_PAGE_SIZE,(hi-lo)*RM_PAGE_SIZE)==NV_ERR_INVALID_STATE);
 alignmentOverride=RM_PAGE_SIZE;
 assert(!calls && d.DevMemoryTable==&v.devMemoryTableNode);
 assert(v.pDmaMappingList==original && original->Data==old);
 assert(original->keyStart==2*RM_PAGE_SIZE && original->keyEnd==6*RM_PAGE_SIZE-1);
 assert(!original->left && !original->right);
 free(old->pMemDesc);
 assert(!intermapDelDmaMapping(NULL,&v,old->DmaOffset));
}
static void check_gap(void){
 Device d={0};VirtualMemory v={.pDevice=&d,.bReserveVaOnAlloc=1};
 failAt=0;
 CLI_DMA_MAPPING_INFO *next=add(&v,3,1);
 assert(!intermapGetDmaMapping(&v,3*RM_PAGE_SIZE-1));
 assert(intermapGetDmaMapping(&v,3*RM_PAGE_SIZE)==next);
 CLI_DMA_MAPPING_INFO *other=add(&v,2,1);
 assert(intermapGetDmaMapping(&v,3*RM_PAGE_SIZE-1)==other);
 assert(intermapGetDmaMapping(&v,3*RM_PAGE_SIZE)==next);
 free(other->pMemDesc);
 assert(!intermapDelDmaMapping(NULL,&v,2*RM_PAGE_SIZE));
 assert(!intermapGetDmaMapping(&v,3*RM_PAGE_SIZE-1));
 assert(intermapGetDmaMapping(&v,3*RM_PAGE_SIZE)==next);
 free(next->pMemDesc);
 assert(!intermapDelDmaMapping(NULL,&v,3*RM_PAGE_SIZE));
 assert(!d.DevMemoryTable && !v.pDmaMappingList);
}
int main(void){
 check_gap();
 puts("DMA gap, adjacent mapping and address reuse OK");
 check_aligned_overlap(3,6);
 check_aligned_overlap(2,5);
 check_aligned_overlap(3,5);
 puts("Overlapping aligned remainders rejected before dmaFreeMap: 3");
 check_registration_cleanup();
 puts("Device table and DMA insertion failure cleanup OK");
 for(int i=0;i<3;i++)checkVAS(i);
 puts("VAS split tree: success + both allocation failures OK");
 int n=0,bad=0;
 for(int a=2;a<6;a++)for(int b=a+1;b<=6;b++)for(int k=0;k<2;k++){
  for(int f=0;f<=(a>2)+(b<6);f++){bad+=run(a,b,f,0,k);n++;}
  bad+=run(a,b,0,42,k);n++;
 }
 printf("split: %d / %d failed\n",bad,n);return !!bad;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ('gcc','clang'):
      for trace in (0,1):
        print(cc, 'NV_RM_PRESSURE_TRACE=', trace, flush=True)
        exe=Path(tmp)/cc
        subprocess.run([cc,f'-DNV_RM_PRESSURE_TRACE={trace}','-std=c17','-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
        if subprocess.run([exe]).returncode:
            sys.exit(1)
