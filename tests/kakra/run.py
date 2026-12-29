"""Compile driver fragments from this checkout, using host boundary doubles."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RM = ROOT / "src/nvidia/src"


def section(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def function(path, signature):
    return section(path.read_text(), signature, "\n}") + "\n}\n"


def bar():
    static = (RM / "kernel/gpu/bus/arch/turing/kern_bus_tu102.c").read_text()
    reuse = (RM / "libraries/mapping_reuse/mapping_reuse.c").read_text()
    status = static.split("status = kbusIncreaseStaticBar1Refcount_HAL", 1)[1]
    return (section(status, "    if (status", "    it = memdescIteratorInit")
            + "\n    return NV_OK;\n}\n"
            + reuse[reuse.index("static NV_STATUS _reusemappingdbAddMappingCallback"):])


def waiters():
    text = (RM / "kernel/gpu/mem_mgr/sem_surf.c").read_text()
    text = text.split("\n_semsurfAddWaiter\n", 1)[1]
    return section(text, "    if (newValue)\n", "\ncleanupIndexListener:")


def descriptors():
    # Route recursive calls through the depth counter; leave the body intact.
    code = function(RM / "kernel/gpu/mem_mgr/mem_desc.c", "void\nmemdescDestroy\n")
    return code.replace("void\nmemdescDestroy\n", "static void destroy_body\n", 1)


def dma():
    text = (RM / "kernel/mem_mgr/virtual_mem.c").read_text()
    create = section(text, "    status = intermapCreateDmaMapping(pClient, pVirtualMemory, &pDmaMappingInfo,",
                     "    if (bBar1P2P)")
    unmap = section(text, "    // Get DMA mapping info.\n    pDmaMappingInfo = intermapGetDmaMapping",
                    "    NvBool bPartialUnmap")
    owner = section(text, "    RsResource *pMappableResource = NULL;",
                    "    CLI_DMA_MAPPING_INFO *pDmaMappingInfoLeft")
    resolve = section(text, "        pMappableResource = pSrcMemoryRef->pResource;",
                      "        pMemorySrc = dynamicCast")
    destroy = section(text.split("\nvirtmemDestruct_IMPL\n", 1)[1],
                      "    NV_ASSERT(pMemDesc);", "    memDestructCommon(pMemory);")
    return (create + "    return status;\n}\n"
            "static int lookup(VM *pVirtualMemory, Params *pParams, unsigned hMemory, Ref *pSrcMemoryRef)\n"
            "{\n    Mapping *pDmaMappingInfo;\n    NvU64 dmaOffset = pParams->dmaOffset;\n"
            + owner + "    if (hMemory) {\n" + resolve + "    }\n" + unmap + "    return NV_OK;\n}\n"
            "static void destroy(VM *pVirtualMemory, unsigned hClient, unsigned hVASpace)\n{\n"
            + destroy + "}\n")


def devices():
    modeset = ROOT / "src/nvidia-modeset"
    return "".join((
        function(modeset / "kapi/src/nvkms-kapi-notifiers.c", "void nvKmsKapiFreeNisoSurface("),
        function(RM / "kernel/gpu/gpu.c", "NV_STATUS gpuGetCeFaultMethodBufferSize_KERNEL("),
        function(modeset / "src/nvkms-rm.c", "NvBool nvRMIdleBaseChannel("),
        function(ROOT / "kernel-open/common/inc/nv-time.h", "static inline NvBool nv_in_hardirq("),
    ))


def main():
    failed = False
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / "probe"
        for name, extract, flags in (("bar", bar, []), ("waiters", waiters, []),
                                     ("descriptors", descriptors, []),
                                     ("dma", dma, ["-DNV_RM_PRESSURE_TRACE=0"]),
                                     ("dma", dma, ["-DNV_RM_PRESSURE_TRACE=1"]),
                                     ("devices", devices, []),
                                     ("devices", devices, ["-DLEGACY_IRQ"])):
            template = (HERE / f"{name}.c").read_text()
            source = template.replace("/* DRIVER */", extract())
            for cc in ("gcc", "clang"):
                print(cc, name, *flags, flush=True)
                subprocess.run([cc, *flags, "-std=gnu17", "-O1", "-g", "-no-pie",
                                "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                                "-x", "c", "-", "-o", exe], input=source, text=True, check=True)
                failed |= subprocess.run([exe]).returncode != 0
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
