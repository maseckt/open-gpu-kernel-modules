"""Host regression checks; no device operations or module builds."""
from pathlib import Path
import os, subprocess as sp, tempfile, shutil, re

fixtures = Path(__file__).resolve().parent
tree = fixtures.parents[1]
drm = tree/'kernel-open/nvidia-drm'
rm = tree/'src/nvidia'
env = dict(os.environ, ASAN_OPTIONS='detect_leaks=1', UBSAN_OPTIONS='halt_on_error=1')

def section(text, a, b):
    start = text.index(a)
    return text[start:text.index(b,start)]

def host(code, name):
    with tempfile.TemporaryDirectory() as d:
        for cc in ('gcc','clang'):
            exe = Path(d)/cc
            sp.run([cc,'-std=c17','-O1','-pthread','-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all','-x','c','-','-o',exe],
                   input=code,text=True,check=True)
            sp.run([exe],check=True,env=env,timeout=45)
            print(cc,name,'OK',flush=True)

def function(text, start):
    return section(text,start,'\n}\n')+'\n}\n'

def sync():
    f = function((drm/'nvidia-drm-os-interface.c').read_text(),'int nv_drm_create_sync_file(')
    host(r'''
#include <assert.h>
#include <errno.h>
#include <stddef.h>
struct dma_fence {int x;};
struct sync_file {int *file;};
static int fd, drops, installs, creates, file, fail;
static struct sync_file sync_obj={&file};
#define get_unused_fd_flags(flags) fd_result()
static int fd_result(void){return fd;}
static void put_unused_fd(int n){assert(n==fd);drops++;}
static void fd_install(int n,int *p){assert(n==fd && p==&file);installs++;}
static struct sync_file *sync_file_create(struct dma_fence *f){
    creates++;return fail?NULL:&sync_obj;
}
''' + f + r'''
int main(void){
 struct dma_fence f={0};
 int nums[]={-EMFILE,-ENOMEM,0,42};
 for(int i=0;i<4;i++)for(fail=0;fail<2;fail++){
    fd=nums[i];drops=installs=creates=0;
    assert(nv_drm_create_sync_file(&f)==(fd<0?fd:fail?-ENOMEM:fd));
    assert(creates==(fd>=0) && drops==(fd>=0 && fail) && installs==(fd>=0 && !fail));
 }
}
''','1711: 8 descriptor cases')

def recovery():
    pci_src = (tree/'kernel-open/nvidia/nv-pci.c').read_text()
    pci = function(pci_src,'static pci_ers_result_t\nnv_pci_error_detected\n')
    slot = function(pci_src,'static pci_ers_result_t\nnv_pci_slot_reset\n')
    tdisp = section(pci_src,'#define NV_TDISP_AER_DVSEC0_OFFSET','\n\n')
    tdisp += '\nstatic NvBool ' + function(pci_src,'\nnv_pci_read_tdisp_tdi_state\n')
    tdisp += function(pci_src,'static void\nnv_pci_report_tdisp_error\n')
    linux = (tree/'kernel-open/nvidia/nv.c').read_text()
    top = function(linux,'irqreturn_t\nnvidia_isr(\n')
    intr = (rm/'arch/nvalloc/unix/src/unix_intr.c').read_text()
    toggle = function(intr,'NvBool osLockShouldToggleInterrupts(')
    common = function(linux,'static irqreturn_t\nnvidia_isr_common_bh(\n    void *data\n)\n{')
    state = function((tree/'kernel-open/common/inc/nv-linux.h').read_text(),
                     'static inline NV_STATUS nv_check_gpu_state(')
    nv = (tree/'kernel-open/common/inc/nv.h').read_text()
    inaccessible = section(nv,'#define NV_IS_DEVICE_INACCESSIBLE(nv)','\n\n')
    bh = function(intr,'static void RmIsrBottomHalf(\n    nv_state_t *pNv\n)\n{')
    # Replace hardware service only; keep the two actual unlock branches.
    bh = bh[:bh.index('    {\n        threadStateInitISR')] + '''
    serviced++;
    pNv->flags |= change;
''' + bh[bh.index('    // UNLOCK:'):]
    host(r'''
#include <stddef.h>
#include <assert.h>
typedef unsigned NvU32,u32;
typedef int NvU8,PORT_MEM_ALLOCATOR,Intr,OS_THREAD_HANDLE,nv_pci_channel_state_t;
typedef unsigned short NvU16;
typedef unsigned long long NvU64;
typedef struct GPU {int (*getProperty)(struct GPU*,int);} OBJGPU;
typedef int NvBool,NV_STATUS,pci_ers_result_t,irqreturn_t,nvidia_stack_t;
enum { NV_FALSE=0,NV_TRUE=1,NV_OK=0,NV_ERR_GPU_IS_LOST=1,IRQ_HANDLED=1,
       NV_DEV_STACK_ISR_BH=0,PCI_VENDOR_ID=0,PCIBIOS_SUCCESSFUL=0 };
enum {pci_channel_io_normal,pci_channel_io_frozen,pci_channel_io_perm_failure};
enum {PCI_ERS_RESULT_DISCONNECT,PCI_ERS_RESULT_CAN_RECOVER,PCI_ERS_RESULT_NEED_RESET};
enum {NV_FLAG_IN_SURPRISE_REMOVAL=1,NV_FLAG_IN_PCIE_ERROR_RECOVERY=2,
TLS_ISR_ALLOCATOR_SIZE=8, GPU_LOCK_FLAGS_SKIP_DEFERRED_WORK=8,GPUS_LOCK_FLAGS_NONE=0};
typedef struct {int flags;} nv_state_t;
struct pci_dev {int error_state,bus,devfn;unsigned vendor,device;};
typedef struct {int irq,total,unhandled;NvU64 last_unhandled;} IrqCount;
typedef struct {
    nv_state_t nv;
    struct pci_dev *pci_dev;
    int tdisp_aer_reported;
    nvidia_stack_t *sp[1];
    IrqCount *irq_count;
    int current_num_irq_tracked,num_intr;
} nv_linux_state_t;
static nv_linux_state_t dev;
static nv_linux_state_t *driver=&dev;
#define pci_get_drvdata(p) driver
#define NV_STATE_PTR(p) (&(p)->nv)
#define READ_ONCE(v) (v)
#define NV_DEV_PRINTF(...) ((void)0)
static int os_tdisp_enabled,reads,reports,readError,idError,saveError,sequence;
static unsigned dvsec,identity;
static int exchange(int *p,int expected,int desired){
    int old=*p;if(old==expected)*p=desired;return old;
}
#define cmpxchg exchange
#define atomic_cmpxchg exchange
static int pci_read_config_dword(struct pci_dev *p,unsigned reg,unsigned *v){
    assert(reg==0xaf8 && (dev.nv.flags&NV_FLAG_IN_PCIE_ERROR_RECOVERY));
    reads++;*v=dvsec;return readError;
}
static void nv_pci_report_error(struct pci_dev *p,unsigned xid,const char *fmt,...){
    assert(xid==79);reports++;
}
static int pci_bus_read_config_dword(int bus,int devfn,int reg,unsigned *v){
    assert(reg==PCI_VENDOR_ID && sequence==0);sequence=1;*v=identity;return idError;
}
static void pci_restore_state(struct pci_dev *p){assert(sequence==1);sequence=2;}
static void pci_clear_master(struct pci_dev *p){assert(sequence==2);sequence=3;}
static int pci_save_state(struct pci_dev *p){assert(sequence==3);sequence=4;return saveError;}
''' + inaccessible + '\n' + state + tdisp + pci + slot + r'''
static int change,serviced,owned,unlocked,tls,mem,flags;
static int pm,loaded,dce,hardware;
static int property(OBJGPU *g,int key){return pm;}
static OBJGPU gpu={property};
#define NV_GET_NV_STATE(g) (&dev.nv)
#define IS_DCE_CLIENT(g) dce
#define PDB_PROP_GPU_IN_PM_CODEPATH 1
#define gpuIsStateLoaded(g) loaded
#define NV_GET_NV_PRIV_PGPU(p) (&gpu)
#define portMemAllocatorCreateOnExistingBlock(...) (mem++,&mem)
#define portMemAllocatorRelease(p) (mem--)
#define tlsIsrInit(p) (tls++)
#define tlsIsrDestroy(p) (tls--)
#define osGetCurrentThread(t) (*(t)=1)
#define rmDeviceGpuLockSetOwner(p,t) (owned=t)
#define rmDeviceGpuLocksRelease(p,f,m) do{assert(owned && tls && mem);unlocked++;flags=f;}while(0)
#define rmDeviceGpuLocksReleaseAndThreadStateFreeDeferredIntHandlerOptimized rmDeviceGpuLocksRelease
''' + bh + r'''
#define NV_GET_NVL_FROM_NV_STATE(nv) (&dev)
#define nv_printf(...) ((void)0)
#define rm_isr_bh(sp,nv) RmIsrBottomHalf(nv)
enum { IRQ_NONE=0,IRQ_WAKE_THREAD=2,NV_FLAG_USES_MSI=4,NV_FLAG_USES_MSIX=8,
       RM_UNHANDLED_TIMEOUT_US=1,RM_THRESHOLD_TOTAL_IRQ_COUNT=10,
       RM_THRESHOLD_UNAHNDLED_IRQ_COUNT=5 };
#define NV_UVM_ENABLE 1
#define IRQ_RETVAL(x) (!!(x))
#define os_get_system_time(s,u) do{*(s)=0;*(u)=0;}while(0)
#define rm_gpu_handle_mmu_faults(s,n,c) (hardware++)
#define nv_uvm_event_interrupt(uuid) (hardware++,NV_OK)
#define rm_isr(s,n,w) (hardware++,*(w)=1,NV_TRUE)
#define nv_kthread_q_schedule_q_item(...) assert(0)
''' + common + toggle + top + r'''
int main(void){
 struct pci_dev p={.vendor=0x10de,.device=0x1234};dev.pci_dev=&p;
 for(int old=0;old<4;old++)for(int mode=0;mode<3;mode++){
    dev.nv.flags=old|(mode==1?NV_FLAG_USES_MSI:mode==2?NV_FLAG_USES_MSIX:0);
    hardware=0;
    assert(nvidia_isr(1,&dev)==(old?IRQ_NONE:IRQ_WAKE_THREAD));
    assert(hardware==(old?0:3));
    if(!old){
        p.error_state=pci_channel_io_frozen;
        assert(nv_pci_error_detected(&p,pci_channel_io_frozen)==PCI_ERS_RESULT_NEED_RESET);
        serviced=owned=unlocked=0;flags=-1;
        assert(nvidia_isr_common_bh(&dev.nv)==IRQ_HANDLED);
        assert(!serviced && unlocked==1 && flags==8 && !tls && !mem);
    }
 }
 for(int old=0;old<4;old++)for(pm=0;pm<2;pm++)
 for(loaded=0;loaded<2;loaded++)for(dce=0;dce<2;dce++){
    dev.nv.flags=old;
    assert(osLockShouldToggleInterrupts(&gpu)==(!old && (dce||(!pm&&loaded))));
 }
 for(int state=0;state<3;state++)for(int cur=0;cur<3;cur++)for(int old=0;old<4;old++){
    p.error_state=cur;dev.nv.flags=old;
    int result=nv_pci_error_detected(&p,state);
    assert(result==(state==0?1:state==1?2:0));
    int fence=state==1 || (state==2 && (cur!=0 || old!=0));
    assert(dev.nv.flags==(old|(fence?2:0)));
 }
 for(int old=0;old<4;old++)for(change=0;change<4;change++){
    dev.nv.flags=old;serviced=unlocked=owned=0;flags=-1;
    assert(nvidia_isr_common_bh(&dev.nv)==IRQ_HANDLED);
    assert(serviced==!old && unlocked==1 && !tls && !mem && flags==((old||change)?8:0));
 }
 for(int i=0;i<2;i++){
    driver=i?&dev:NULL;dev.pci_dev=NULL;dev.nv.flags=0;
    assert(nv_pci_error_detected(&p,pci_channel_io_frozen)==PCI_ERS_RESULT_DISCONNECT);
    assert(nv_pci_slot_reset(&p)==PCI_ERS_RESULT_DISCONNECT);
    assert(!sequence && !dev.nv.flags);
 }
 dev.pci_dev=&p;
 p.error_state=pci_channel_io_normal;
 assert(nv_pci_error_detected(&p,pci_channel_io_normal)==PCI_ERS_RESULT_CAN_RECOVER);
 assert(nv_pci_error_detected(&p,pci_channel_io_perm_failure)==PCI_ERS_RESULT_DISCONNECT);
 assert(nv_check_gpu_state(&dev.nv)==NV_OK);
 for(int enabled=0;enabled<2;enabled++)for(int i=0;i<6;i++){
    os_tdisp_enabled=enabled;dev.tdisp_aer_reported=reads=reports=dev.nv.flags=0;
    p.error_state=pci_channel_io_frozen;
    dvsec=i<4?((unsigned)i<<30):i==4?0xffffffffU:0xc0000000U;
    readError=i==5;
    for(int repeat=0;repeat<2;repeat++)
        assert(nv_pci_error_detected(&p,pci_channel_io_frozen)==PCI_ERS_RESULT_NEED_RESET);
    assert(reads==enabled && reports==(enabled && i==3));
    assert(nv_check_gpu_state(&dev.nv)==NV_ERR_GPU_IS_LOST);
 }
 os_tdisp_enabled=0;
 for(int cur=0;cur<3;cur++)for(int i=0;i<5;i++){
    sequence=dev.nv.flags=0;p.error_state=pci_channel_io_frozen;
    assert(nv_pci_error_detected(&p,pci_channel_io_frozen)==PCI_ERS_RESULT_NEED_RESET);
    p.error_state=cur;idError=i==1;saveError=i==4;
    identity=i==2?0xffffffffU:i==3?0x123510deU:0x123410deU;
    assert(nv_pci_slot_reset(&p)==PCI_ERS_RESULT_DISCONNECT);
    assert(sequence==((i==0||i==4)?4:1));
    assert(p.error_state==(cur==pci_channel_io_perm_failure?cur:pci_channel_io_normal));
    assert(nv_check_gpu_state(&dev.nv)==NV_ERR_GPU_IS_LOST);
    assert(nv_pci_error_detected(&p,pci_channel_io_perm_failure)==PCI_ERS_RESULT_DISCONNECT);
    assert(nv_check_gpu_state(&dev.nv)==NV_ERR_GPU_IS_LOST);
 }
}
''','1647: 12 ISR, 32 interrupt toggles, 36 AER, 16 bottom-half, 2 detached, 1 nonfatal, 12 TDISP, 15 slot reset cases')

def queue():
    src=(rm/'src/kernel/gpu/gpu.c').read_text()
    code=section(src,'#define GPU_OOB_XID_QUEUE_CAPACITY','/*!\n * @brief Populate an NV2080_CTRL_INTERNAL_LOG_OOB_XID_PARAMS')
    code+=function(src,'static void\n_gpuInitOobXidParams\n')
    code+=section(src,'static void _gpuScheduleOobXidDrain(','/*!')
    code+=function(src,'static void\n_gpuLogOobXidMessageWorkItem\n')
    code+=function(src,'static void\n_gpuDeferOobXidMessage\n')
    code+=function(src,'static void\n_gpuScheduleOobXidDrain\n')
    code+=function(src,'void\ngpuLogOobXidMessage_KERNEL\n')
    header=(fixtures/'queue.h').read_text()
    host(header+'\n'+code+(fixtures/'queue-main.c').read_text(),
         '1578: dispatch, FIFO, saturation, reset, resume and teardown')
    host(header+'\n'+(fixtures/'concurrent.h').read_text()+'\n'+code+(fixtures/'concurrent.c').read_text(),
         '1578: four producers, one worker, 40000 submissions')

def fences():
    f=(drm/'nvidia-drm-fence.c').read_text()
    prime=section(f,'static const struct dma_fence_ops nv_drm_gem_prime_fence_ops','\n};')
    sem=section(f,'static const struct dma_fence_ops nv_drm_semsurf_fence_ops','\n};')
    guard=section(f,'#if defined(NV_DMA_FENCE_HAS_INLINE_LOCK)','struct nv_drm_fence_context;')
    for cc in ('gcc','clang'):
        for modern in (False,True):
            flags=['-DNV_DMA_FENCE_HAS_INLINE_LOCK'] if modern else []
            def ops(text):
                return sp.check_output([cc,'-E','-P','-x','c',*flags,'-'],input=guard+text,text=True)
            p,s=ops(prime),ops(sem)
            for field in ('.release =','.wait ='):
                assert (field in s)==(not modern)
                assert field in p, 'PRIME wait policy changed'
    assert re.search(r'struct nv_drm_semsurf_fence \{\s+struct dma_fence base;',f)
    wait=function(f,'static signed long\nnv_drm_gem_prime_fence_op_wait(')
    host(r'''
#include <limits.h>
#include <stdbool.h>
#include <assert.h>
struct dma_fence {int x;};
#define MAX_SCHEDULE_TIMEOUT LONG_MAX
#define msecs_to_jiffies(ms) (ms*3)
#define dma_fence_default_wait(f,i,t) (t)
''' + wait + r'''
int main(void){
 struct dma_fence f={0};
 long times[]={0,1,96,12345,LONG_MAX-1,LONG_MAX};
 for(int i=0;i<6;i++)for(int intr=0;intr<2;intr++){
    long t=times[i];
    assert(nv_drm_gem_prime_fence_op_wait(&f,intr,t)==(t==LONG_MAX?288:t));
 }
}
''','1597: both callback configurations + 12 wait cases')




def prime():
    f=(drm/'nvidia-drm-fence.c').read_text()
    release=function(f,'static void nv_drm_pinned_fence_release(')
    assert re.search(r'struct nv_drm_prime_fence \{\s+struct dma_fence base;',f)
    create=function(f,'static struct dma_fence *__nv_drm_prime_fence_context_create_fence(')
    host(r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
struct dma_fence {int refs;};
struct nv_drm_prime_fence {struct dma_fence base; int list_entry; int lock;};
struct nv_drm_prime_fence_context {int lock; unsigned last_seqno;};
static int pins,fail,live,locked,wraps;
#define BUILD_BUG_ON(x) _Static_assert(!(x),"layout")
#define dma_fence_free(f) do{assert(pins && !(f)->refs);nv_drm_free(f);}while(0)
#define THIS_MODULE NULL
#define try_module_get(m) (fail==2?0:++pins)
#define module_put(m) do{assert(pins>0);--pins;}while(0)
#define nv_drm_calloc(n,s) (fail==1?NULL:(live++,calloc(n,s)))
#define nv_drm_free(p) do{assert(live>0);--live;free(p);}while(0)
#define spin_lock(p) do{assert(!locked);locked=1;}while(0)
#define spin_unlock(p) do{assert(locked);locked=0;}while(0)
#define spin_lock_init(p) ((void)0)
#define INIT_LIST_HEAD(p) ((void)0)
#define dma_fence_init(p,...) do{assert(locked);(p)->refs=1;}while(0)
#define dma_fence_get(p) ((p)->refs++)
#define list_add_tail(...) ((void)0)
#define nv_drm_gem_prime_force_fence_signal(c) (wraps++)
#define ERR_PTR(r) ((struct dma_fence*)(intptr_t)(r))
''' + release + create + r'''
static void put(struct dma_fence *f){
    if(!--f->refs)nv_drm_pinned_fence_release(f);
}
int main(void){
 struct nv_drm_prime_fence_context c={0};
 for(int i=0;i<256;i++){
    fail=1;
    assert(__nv_drm_prime_fence_context_create_fence(&c,1)==ERR_PTR(-ENOMEM));
    assert(!pins && !live && !locked);
    fail=2;
    assert(__nv_drm_prime_fence_context_create_fence(&c,2)==ERR_PTR(-ENODEV));
    assert(!pins && !live && !locked);
    fail=0;
    struct dma_fence *a=__nv_drm_prime_fence_context_create_fence(&c,99);
    struct dma_fence *b=__nv_drm_prime_fence_context_create_fence(&c,1);
    assert(pins==2 && live==2 && !locked && wraps==i+1);
    dma_fence_get(a);
    put(a); put(b); put(a);
    assert(pins==2);
    put(b); assert(pins==1 && live==1);
    put(a); assert(!pins && !live);
 }
}
''','1597: 256 PRIME lifetime rounds')


def locks():
    f=(rm/'src/kernel/core/locks.c').read_text()
    body=function(f,'NvU32\nrmDeviceGpuLocksRelease(')
    body+=function(f,'NV_STATUS\nrmDeviceGpuLocksReleaseAndThreadStateFreeDeferredIntHandlerOptimized(')
    host(r'''
#include <assert.h>
#include <stddef.h>
typedef unsigned NvU32,NV_STATUS;
typedef struct {int *pDpcThreadState;} OBJGPU;
typedef struct {int (*getProperty)(void*,int);} OBJSYS;
typedef struct {unsigned state;} INFO;
typedef struct {INFO *pLockInfo;} CALL_CONTEXT;
static INFO info;
static CALL_CONTEXT context={&info};
static OBJGPU gpu;
static int group,work,processed,freed,releases,unlockResult,hasContext;
static unsigned mask;
static struct {unsigned gpusLockedMask;} rmGpuLockInfo={3};
static int prop(void *p,int key){return group;}
static OBJSYS sys={prop};
#define SYS_GET_INSTANCE() (&sys)
#define PDB_PROP_SYS_IS_GSYNC_ENABLED 1
#define NV_OK 0
#define NV_ASSERT assert
#define GPU_LOCK_FLAGS_SKIP_DEFERRED_WORK 8
#define RM_LOCK_STATES_GPU_GROUP_LOCK_ACQUIRED 1
#define gpumgrGetGpuMask(p) mask
#define gpumgrGetNextGpu(m,i) ((m)&&!(*(i))++?&gpu:NULL)
#define _rmGpuAllocLockIsOwner() 0
#define _rmGpuLocksHandleDeferredWork(m) do{assert(m==(group?3:mask));work++;}while(0)
#define _rmGpuLocksRelease(m,fl,p,a) (releases++,unlockResult)
#define resservGetTlsCallContext() (hasContext?&context:NULL)
#define threadStateOnlyProcessWorkISRAndDeferredIntHandler(...) do{assert(!releases);processed++;}while(0)
#define threadStateOnlyFreeISRAndDeferredIntHandler(...) do{assert(releases==1);freed++;}while(0)
''' + body + r'''
int main(void){
 for(group=0;group<2;group++)for(mask=0;mask<2;mask++)
 for(unlockResult=0;unlockResult<2;unlockResult++)for(hasContext=0;hasContext<2;hasContext++)
 for(int skip=0;skip<2;skip++)for(int opt=0;opt<2;opt++){
    info.state=3; work=processed=freed=releases=0;
    int active=group||mask;
    int rc=(opt?rmDeviceGpuLocksReleaseAndThreadStateFreeDeferredIntHandlerOptimized:
         rmDeviceGpuLocksRelease)(&gpu,skip?8:0,NULL);
    assert(rc==(active?unlockResult:0) && releases==active);
    assert(work==(active&&!skip) && processed==(opt&&mask) && freed==processed);
    assert(info.state==((active&&hasContext)?2:3));
 }
}
''','1647: 64 device unlock paths')
    assert f.count('if (!(flags & GPU_LOCK_FLAGS_SKIP_DEFERRED_WORK))')==2


def fence_retirement():
    f=(drm/'nvidia-drm-fence.c').read_text()
    parts=[
        'static void nv_drm_pinned_fence_release(',
        'static inline void\n__nv_drm_prime_fence_signal(',
        'static void nv_drm_gem_prime_force_fence_signal(',
        'static void nv_drm_gem_prime_fence_event\n',
        'static void __nv_drm_prime_fence_context_destroy(',
        'static struct dma_fence *__nv_drm_prime_fence_context_create_fence(',
        'static inline NvU64\n__nv_drm_get_semsurf_fence_seqno(',
        'static void\n__nv_drm_semsurf_force_complete_pending(',
        'static void\n__nv_drm_semsurf_ctx_add_pending(',
        'static struct dma_fence *__nv_drm_semsurf_fence_ctx_create_fence(',
    ]
    code='\n'.join(function(f,marker) for marker in parts)
    fixture=(fixtures/'fence-retirement.c').read_text()
    for modern in (False,True):
        config=('#define NV_DRM_FENCE_DETACHES_ON_SIGNAL\n'
                '#define NV_DMA_FENCE_OPS_HAS_USE_64BIT_SEQNO\n') if modern else ''
        host(config+fixture.replace('/* DRIVER_FUNCTIONS */',code),
             f'1597: pending lists, external refs and delayed free, detach={modern}')


def semsurf():
    f=(drm/'nvidia-drm-fence.c').read_text()
    release=function(f,'static void nv_drm_pinned_fence_release(')
    create=function(f,'static struct dma_fence *__nv_drm_semsurf_fence_ctx_create_fence(')
    for modern in (False,True):
        config='#define NV_DRM_FENCE_DETACHES_ON_SIGNAL\n' if modern else ''
        host(config+r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
typedef uint64_t NvU64;
struct dma_fence {int refs;};
struct nv_drm_semsurf_fence {struct dma_fence base; int lock;NvU64 wait_value;};
struct nv_drm_device {int dummy;};
struct nv_drm_semsurf_fence_ctx {int dummy;};
static int fail,pins,live;
static NvU64 timeout;
#define NV_DRM_SEMAPHORE_SURFACE_FENCE_MAX_TIMEOUT_MS 5000
#define BUILD_BUG_ON(x) _Static_assert(!(x),"layout")
#define try_module_get(m) (fail==2?0:++pins)
#define module_put(m) do{assert(pins==1);--pins;}while(0)
#define nv_drm_calloc(n,s) (fail==1?NULL:(live++,calloc(n,s)))
#define nv_drm_free(p) do{--live;free(p);}while(0)
#define dma_fence_free(p) nv_drm_free(p)
#define spin_lock_init(p) ((void)0)
#define dma_fence_init(p,...) ((p)->refs=1)
#define __nv_drm_semsurf_ctx_add_pending(ctx,f,t) (timeout=(t))
#define ERR_PTR(r) ((struct dma_fence*)(intptr_t)(r))
''' + release + create + r'''
int main(void){
 NvU64 limits[]={0,1,4999,5000,5001,UINT64_MAX};
 for(fail=0;fail<3;fail++)for(int i=0;i<6;i++){
    NvU64 t=limits[i];
    struct dma_fence *f=__nv_drm_semsurf_fence_ctx_create_fence(NULL,NULL,42,t);
    if(fail==1){assert(f==ERR_PTR(-ENOMEM) && !pins && !live);continue;}
#ifndef NV_DRM_FENCE_DETACHES_ON_SIGNAL
    if(fail==2){assert(f==ERR_PTR(-ENODEV) && !pins && !live);continue;}
    assert(pins==1);
    nv_drm_pinned_fence_release(f);
#else
    assert(!pins);
    dma_fence_free(f);
#endif
    assert(timeout==((t && t<5000)?t:5000) && !pins && !live);
 }
}
''',f'1597: 18 semaphore cases, detach={modern}')


def kapi():
    for cc in ('gcc', 'clang'):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'cc').symlink_to(shutil.which(cc))
            sp.run(['python3', 'tests/kapi-device/run.py'], cwd=tree,
                   env=dict(env, PATH=d+os.pathsep+env['PATH']), check=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run with Python assertions enabled')
    sync()
    kapi()
    recovery()
    locks()
    queue()
    fences()
    prime()
    semsurf()
    fence_retirement()
