#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t NvU64;
typedef uint32_t NvU32;
typedef int NV_STATUS, NvBool, nv_state_t, nv_linux_state_t, nv_dma_device_t;
typedef void *NvP64;
#define NV_API_CALL
#define NV_U32_MAX UINT32_MAX
#define NV_U64_MAX UINT64_MAX
enum { NV_OK, NV_ERR_INVALID_STATE, NV_ERR_INVALID_ARGUMENT, NV_ERR_INVALID_ADDRESS,
       NV_ERR_NO_MEMORY, NV_ERR_NOT_SUPPORTED, NV_TRUE=1, NV_FALSE=0, PAGE_SIZE=4096 };
struct scatterlist { NvU64 addr,length; unsigned offset; int page; };
struct sg_table { struct scatterlist *sgl; unsigned nents,orig_nents; };
typedef struct { unsigned page_count,sg_map_count; struct sg_table sgt; } nv_dma_submap_t;
typedef struct { NvU64 page_count; unsigned count; nv_dma_submap_t *maps; } nv_dma_map_t;
#define NV_FOR_EACH_DMA_SUBMAP(dm,sm,i) for(i=0,sm=(dm)->maps;i<(dm)->count;i++,sm++)
#define for_each_sg(head,sg,n,j) for(j=0,sg=(head);j<(n);j++,sg++)
#define sg_dma_address(s) ((s)->addr)
#define sg_dma_len(s) ((s)->length)
#define sg_phys(s) ((s)->addr)
#define sg_page(s) ((s)->page)
#define nv_printf(...)
#define NV_DMA_DEV_PRINTF(...)
#define nv_create_dma_map_scatterlist(m) NV_OK
#define nv_map_dma_map_scatterlist(m) NV_OK
#define nv_destroy_dma_map_scatterlist(m) assert(0)
#define nv_dma_unmap_scatterlist(m) unmaps++
#define nv_dma_is_addressable(...) 1
#define NV_GET_NVL_FROM_NV_STATE(n) NULL
#define NV_IS_SOC_DISPLAY_DEVICE(n) 0
#define WARN_ON(x) (x)
#define NV_PRINT_AT(...)
#define get_order(...) 0
#define atomic64_inc(...)
#define CONFIG_DMA_SHARED_BUFFER
typedef int NvS32;
enum { NV_ERR_OPERATING_SYSTEM=20, DMA_TO_DEVICE, DMA_BIDIRECTIONAL };
static struct dma_buf { NvU64 size; int refs; } buf;
static struct dma_buf_attachment { int unused; } attachment;
static struct sg_table mapped;
typedef struct {
    struct dma_buf *dma_buf;
    struct dma_buf_attachment *dma_attach;
    struct sg_table *sgt;
    int direction;
} nv_dma_buf_t;
static int fault,attached,mappings;
#define IS_ERR_OR_NULL(p) (!(p))
#define os_alloc_mem(out,n) (fault==1 ? NV_ERR_NO_MEMORY : (*(out)=malloc(n),NV_OK))
#define os_free_mem free
#define get_dma_buf(b) ((b)->refs++)
#define dma_buf_get(fd) (fault==4 ? NULL : (buf.refs++,&buf))
#define dma_buf_put(b) ((b)->refs--)
#define dma_buf_attach(b,d) (fault==2 ? NULL : (attached++,&attachment))
#define dma_buf_detach(b,a) attached--
#define dma_buf_map_attachment(a,d) (fault==3 ? NULL : (mappings++,&mapped))
#define dma_buf_unmap_attachment(a,s,d) mappings--
typedef struct {
    struct { NvU64 phys_addr; } page_table[16];
    struct { int peer_io,contig; } flags;
    int cache_type,order;
    void *import_sgt,*import_priv;
} nv_alloc_t;
static nv_alloc_t alloc;
static int errors,total,unmaps,releases;
#define nvos_create_alloc(d,n) (&alloc)
#define nvos_free_alloc(p) releases++
static NvU64 os_page_size;
static unsigned os_page_shift;
#define NV_ALIGN_UP64(x,a) (((NvU64)(x)+(a)-1)&~((a)-1))
struct NvKmsKapiDevice { struct { int coherent; } isoIOCoherencyModes; };
struct NvKmsKapiMemory {
    NvU64 size;
    int hRmHandle,isVidmem;
    struct { int layout; } surfaceParams;
};
typedef struct { void *sgt,*gem; } NVOS32_DESCRIPTOR_TYPE_OS_SGT_PTR_PARAMETERS;
typedef struct { NvU64 limit; int type,descriptorType,attr,attr2; void *descriptor; }
    NV_OS_DESC_MEMORY_ALLOCATION_PARAMS;
static struct NvKmsKapiMemory result;
static NvU64 seen;
#define AllocMemoryObjectAndHandle(d,h) (*(h)=1,&result)
#define FLD_SET_DRF(...) 0
#define nvRmApiAlloc(a,b,c,d,p) (seen=(p)->limit,0)
#define nvKmsKapiLogDeviceDebug(...)
#define nvKmsKapiFreeRmHandle(...)
#define FreeMemory(...)
enum { NVOS32_TYPE_PRIMARY, NVOS32_DESCRIPTOR_TYPE_OS_SGT_PTR,
       NVOS32_DESCRIPTOR_TYPE_OS_DMA_BUF_PTR, NvKmsSurfaceMemoryLayoutPitch,
       NVOS_STATUS_SUCCESS=0 };
/* DRIVER */

static void check(int ok) { total++; errors+=!ok; }
int main(void)
{
    struct NvKmsKapiDevice dev={0};
    NvU64 sizes[]={1,4096,0xfffff000ULL,1ULL<<32,(1ULL<<32)+4096,9ULL<<30};
    for(unsigned i=0;i<sizeof(sizes)/sizeof(*sizes);i++) {
        NvU64 n=sizes[i];
        GetSystemMemoryHandleFromSgt(&dev,NULL,NULL,n-1);
        check(result.size==n && seen==n-1);
        GetSystemMemoryHandleFromDmaBuf(&dev,NULL,n-1);
        check(result.size==n && seen==n-1);
        buf.size=n;
        for(int fd=0;fd<=1;fd++)
        for(fault=0;fault<=3+fd;fault++) {
            fd_size_t from_fd=0;
            ptr_size_t from_ptr=0;
            nv_dma_device_t dma=0;
            struct sg_table *sg=NULL;
            nv_dma_buf_t *priv=NULL;
            int rc=fd ? nv_dma_import_from_fd(&dma,1,1,&from_fd,&sg,&priv)
                      : nv_dma_import_dma_buf(&dma,&buf,0,&from_ptr,&sg,&priv);
            int ok=rc==(fault==0 ? NV_OK : fault==1 ? NV_ERR_NO_MEMORY : NV_ERR_OPERATING_SYSTEM);
            if(!fault) ok &= (fd?from_fd:from_ptr)==n && buf.refs==1 && sg==&mapped &&
                              priv && priv->direction==(fd?DMA_TO_DEVICE:DMA_BIDIRECTIONAL);
            else ok &= !priv && !sg;
            nv_dma_release_dma_buf(priv);
            check(ok && !buf.refs && !attached && !mappings);
        }
    }
    for(os_page_shift=12;os_page_shift<=16;os_page_shift+=4) {
        NvU64 count=0;
        os_page_size=1ULL<<os_page_shift;
        for(unsigned i=0;i<sizeof(sizes)/sizeof(*sizes);i++)
            check(!pages(0,NULL,NULL,sizes[i],&count) &&
                  count==1+(sizes[i]-1)/os_page_size);
        check(pages(0,NULL,NULL,0,&count)!=NV_OK);
        NvU64 max_size=UINT64_MAX;
        check(pages(0,NULL,NULL,max_size,&count)!=NV_OK);
        check(pages(0,NULL,NULL,os_page_size<<32,&count)!=NV_OK);
    }
    for(int physical=0;physical<2;physical++)
    for(int first=1;first<=3;first++)
    for(int second=0;second<=3;second++)
    for(int expected=1;expected<=6;expected++) {
        struct scatterlist sg[]={{4096,first*4096,0,physical},{65536,second*4096,0,physical}};
        struct sg_table table={sg,2,2};
        nv_dma_submap_t map={expected,2,table};
        nv_dma_map_t dma={expected,1,&map};
        NvU64 out[16];
        int short_map=first+second<expected;
        for(int reg=0;reg<2;reg++) {
            void *priv=NULL;
            memset(out,0,sizeof(out));
            unmaps=releases=0;
            int status=reg ? nv_register_sgt(NULL,out,expected,0,&priv,&table,NULL,0)
                           : nv_dma_map_scatterlist(NULL,&dma,out);
            int ok=(status!=NV_OK)==short_map && out[expected]==0;
            if(reg) ok &= releases==short_map && priv==(short_map?NULL:&alloc);
            else ok &= unmaps==short_map;
            if(!short_map) for(int i=0;i<expected;i++)
                ok &= out[i]==(i<first?4096+i*4096:65536+(i-first)*4096);
            check(ok);
        }
    }
    printf("DMA import failures=%d/%d\n",errors,total);
    return errors!=0;
}
