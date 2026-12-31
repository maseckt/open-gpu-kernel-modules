"""Compile pool regression fixtures against the selected source tree."""
from pathlib import Path
import re,sys,subprocess as sp,tempfile
here=Path(__file__).resolve().parent
tree=Path(sys.argv[1]).resolve()
rm=tree/'src/nvidia'
pool=(rm/'src/kernel/mem_mgr/pool_alloc.c').read_text()
lib=(rm/'src/libraries/poolalloc/poolalloc.c').read_text()
ctx=(rm/'src/kernel/mem_mgr/ctx_buf_pool.c').read_text()
def fn(s,name):
    a=s.index(name)
    return s[a:s.index('\n}',a)+2]+'\n'
def run(c,opts=()):
    with tempfile.TemporaryDirectory() as tmp:
        for cc in ('gcc','clang'):
            e=Path(tmp)/cc
            sp.run([cc,'-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',*opts,
                    '-x','c','-','-o',e],input=c,text=True,check=True)
            assert sp.run([e],timeout=10).returncode==0
header=(rm/'inc/kernel/mem_mgr/pool_alloc.h').read_text()
prefix=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned NvU32,NvBool;
typedef unsigned long long NvU64;
typedef int NvS32,NV_STATUS,OBJGPU,PMA,PORT_MUTEX;
#define NV_TRUE 1
#define NV_FALSE 0
#define NV_OK 0
#define NV_ERR_INVALID_ARGUMENT 31
#define NV_ERR_INVALID_PARAMETER 32
#define NV_ERR_NO_MEMORY 81
#define NV_ERR_INVALID_STATE 64
#define NV_ASSERT assert
#define NV_ASSERT_OR_RETURN(a,b) do{if(!(a))return b;}while(0)
#define NV_ASSERT_OR_RETURN_VOID(a) assert(a)
#define NV_ASSERT_OR_GOTO(a,b) do{if(!(a))goto b;}while(0)
#define NV_ASSERT_OK_OR_GOTO(s,x,l) do{if((s=(x)))goto l;}while(0)
#define NV_CHECK_OK_OR_GOTO(s,v,x,l) NV_ASSERT_OK_OR_GOTO(s,x,l)
#define NV_PRINTF(...) ((void)0)
#define NV_U64_MAX (~0ULL)
#define NV_DIV_AND_CEIL(a,b) (((a)+(b)-1)/(b))
#define portMemSet memset
'''
prefix+=header[header.index('typedef enum\n{\n    POOL_CONFIG_GMMU_FMT_1'):header.index('/* ------------------------------- Public Interface',header.index('}POOL_CONFIG_MODE;'))]
prefix+=''.join(re.findall(r'^#define PMA_CHUNK_SIZE_.*\n',pool,re.M))
prefix+=pool[pool.index('typedef enum\n{\n    RM_POOL_IDX_256G'):pool.index('/*!\n *            Locking')]
info=pool[pool.index('struct RM_POOL_ALLOC_MEM_RESERVE_INFO\n'):pool.index('/* ------------------------------------ Static functions')]
