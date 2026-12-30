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


def retries():
    text = (RM / "kernel/mem_mgr/system_mem.c").read_text()
    retry = section(text, "        if (rmStatus != NV_OK)\n        {\n            if (bRetry)",
                    "    } while (bRetry);")
    return (section(text, "    NvBool retried =", "\n#endif")
            + "\n    do {\n        rmStatus = remaining-- > 0 ? 1 : 0;\n"
            + retry + "    } while (bRetry);\n    if (late) goto failed_free_memdesc;\n"
            + section(text, "    if (retried)\n        NV_PRESSURE_EVENT(SYSMEM_RETRY_OK", "\n#endif")
            + "\n    return 0;\nfailed_free_memdesc:\n"
            + section(text, "    if (retried)\n        NV_PRESSURE_EVENT(SYSMEM_RETRY_FAIL", "\n#endif")
            + "\n    return 1;\n}\n")


def counters():
    ko = ROOT / "kernel-open"
    hdr = (ko / "common/inc/nv-vram-pressure.h").read_text()
    assert hdr == (ROOT / "src/common/sdk/nvidia/inc/nv-vram-pressure.h").read_text()
    os = (ko / "nvidia/os-interface.c").read_text()
    proc = (ko / "nvidia/nv-procfs.c").read_text()
    video = (RM / "kernel/mem_mgr/video_mem.c").read_text().split("stdmemDumpInputAllocParams(pAllocData, pCallContext);", 1)[1]
    return (section(hdr, "#define NV_PRESSURE_LIST", "\n#else")
            + "\n" + section(os, "/* Adapted from Kai Krakow's 0149.", "\n#endif")
            + "\n" + section(proc, "#define NV_PRESSURE_NAME", "\n#endif")
            + "\nstatic int video(int chargeResult, int rmStatus) {\n"
            "    struct { NvU64 size; } request = {4096}, *pAllocData = &request;\n"
            + section(video, "    if (!IS_MIG_ENABLED(pGpu))", "    if (pCallContext->secInfo")
            + section(video, "    if (rmStatus == NV_ERR_NO_MEMORY)\n        NV_PRESSURE_EVENT", "\n#endif")
            + "\n    return rmStatus;\n}\n")


def pressure():
    gem = ROOT / "kernel-open/nvidia-drm/nvidia-drm-gem-nvkms-memory.c"
    server = (RM / "libraries/resserv/src/rs_server.c").read_text().split("\nserverInterUnmap\n", 1)[1]
    return (function(gem, "int nv_drm_gem_alloc_nvkms_memory_ioctl(")
            + "static int unmap(int delta, int prologue, int result) {\n"
            "    struct { NvU64 dmaOffset, size; } params = {8192,8192}, *pParams=&params;\n"
            "    int status=0;\n"
            + section(server, "    status = serverResLock_Prologue(",
                      "    serverInterUnmap_Epilogue").replace(
                          "serverResLock_Prologue(pServer, LOCK_ACCESS_WRITE, pLockInfo, &releaseFlags, 0)", "0")
            + "    return status;\n}\n")


def hotplug():
    drv = ROOT / "kernel-open/nvidia-drm/nvidia-drm-drv.c"
    text = drv.read_text()
    kms = ROOT / "src/nvidia-modeset/src/nvkms.c"
    unload = text.split("static void nv_drm_dev_unload(", 1)[1]
    kapi = (ROOT / "src/nvidia-modeset/kapi/src/nvkms-kapi.c").read_text()
    return ("static void prepare(struct NvKmsGetNextEventParams *params, struct Device *device) {\n"
            + section(kapi, "        kmsEventParams.reply.event.u.dpyCpTopologyChanged.topology =",
                      "        if (!nvkms_ioctl_from_kapi").replace("kmsEventParams.", "params->")
            + "}\n" + function(kms, "void *nvKmsOpen(\n")
            + function(kms, "static NvBool GetNextEvent(")
            + section(text, "struct nv_drm_display_event {", "static void nv_drm_event_callback(")
            + function(drv, "static void nv_drm_event_callback(")
            + "static void start(struct nv_drm_device *nv_dev) {\n"
            + section(text, "    INIT_DELAYED_WORK(&nv_dev->hotplug_event_work", "    init_waitqueue_head(&nv_dev->flip_event_wq)")
            + "}\n"
            + "static void stop(struct nv_drm_device *nv_dev) {\n"
            + section(unload, "    atomic_set(&nv_dev->enable_event_handling, false);",
                      "    /* Clean up output polling */")
            + "}\n")


def display():
    drm = ROOT / "kernel-open/nvidia-drm"
    text = (drm / "nvidia-drm-crtc.c").read_text()
    dup = text.split("\nnv_drm_plane_atomic_duplicate_state(", 1)[1]
    destroy = text.split("static inline void __nv_drm_plane_atomic_destroy_state(", 1)[1]
    return (function(drm / "nvidia-drm-drv.c", "static int nv_drm_grant_sub_ownership(")
            + "static void duplicate(Plane *nv_plane_state, Plane *nv_old_plane_state) {\n"
            + section(dup, "#if defined(NV_DRM_HAS_HDR_OUTPUT_METADATA)",
                      "    nv_plane_state->lms_to_itp_ctm =")
            + "}\nstatic void destroy(Plane *nv_drm_plane_state) {\n"
            + section(destroy, "#if defined(NV_DRM_HAS_HDR_OUTPUT_METADATA)",
                      "    drm_property_blob_put(nv_drm_plane_state->lms_to_itp_ctm);")
            + "}\n")


def timers():
    kms = ROOT / "src/nvidia-modeset/src"
    linux = ROOT / "kernel-open/nvidia-modeset/nvidia-modeset-linux.c"
    return (function(linux, "void nvkms_free_timer(")
            + function(linux, "static void nvkms_kthread_q_callback(void *arg)\n{")
            + function(kms / "nvkms-vrr.c", "static void\nVrrUnstallTimer(")
            + function(kms / "nvkms-hw-flip.c", "static void\nTryToDoPostFlipIMP(")
            + function(kms / "nvkms-evo.c", "static void GpuCpuTimeDiffRefreshTimerFired("))


def lut():
    kms = ROOT / "src/nvidia-modeset/src"
    free = (kms / "nvkms-evo.c").read_text().split("NvBool nvFreeDevEvo(", 1)[1]
    return (function(kms / "nvkms-lut.c", "void nvFreeLutSurfacesEvo(")
            + function(kms / "nvkms-lut.c", "NvBool nvAllocLutSurfacesEvo(")
            + function(kms / "nvkms-evo3.c", "void nvSetupOutputLUT5(")
            + "static void teardown(NVDevEvoPtr pDevEvo) {\n"
            + section(free, "    if (pDevEvo->pNvKmsOpenDev != NULL)", "    nvFreeCoreChannelEvo(")
            + "}\n")


def imports():
    ko = ROOT / "kernel-open/nvidia"
    dma = ko / "nv-dma.c"
    osmem = (ROOT / "src/nvidia/arch/nvalloc/unix/src/osmemdesc.c").read_text()
    kapi = (ROOT / "src/nvidia-modeset/kapi/src/nvkms-kapi.c").read_text()
    helper = osmem.split("_createMemdescFromDmaBufSgtHelper\n", 1)[1]
    dmabuf = ko / "nv-dmabuf.c"
    size_types = []
    for path in ("FileHandle", "DmaBufPtr"):
        body = osmem.split("osCreateOsDescriptorFrom" + path + "\n", 1)[1]
        size_types.append(body.split(" size = 0;", 1)[0].split()[-1])
    return (function(dma, "static NV_STATUS nv_load_dma_map_scatterlist(")
            + function(dma, "static NV_STATUS nv_dma_map_scatterlist(")
            + function(ko / "nv.c", "NV_STATUS NV_API_CALL nv_register_sgt(")
            + function(dmabuf, "NV_STATUS NV_API_CALL nv_dma_import_dma_buf\n")
            + function(dmabuf, "NV_STATUS NV_API_CALL nv_dma_import_from_fd\n")
            + function(dmabuf, "void NV_API_CALL nv_dma_release_dma_buf\n")
            + f"typedef {size_types[0]} fd_size_t;\ntypedef {size_types[1]} ptr_size_t;\n"
            + "static NV_STATUS pages(" + section(helper, "    NvU", "    MEMORY_DESCRIPTOR **ppMemDesc,")
            + "    NvU64 *pages_out) {\n    NvU64 osPageCount;\n"
            + section(helper, "    // Align size up", "    NV_ASSERT((pMemDataReleaseCallback")
            + "    *pages_out=osPageCount; return NV_OK;\n}\n"
            + section(kapi, "static struct NvKmsKapiMemory*\nGetSystemMemoryHandleFromDmaBufSgtHelper",
                      "static NvBool RmGc6BlockerRefCntAction"))


def prime():
    ko = ROOT / "kernel-open"
    dma = ko / "nvidia/nv-dma.c"
    gem = ko / "nvidia-drm/nvidia-drm-gem-dma-buf.c"
    return (function(dma, "NV_STATUS NV_API_CALL nv_dma_import_sgt\n")
            + function(dma, "void NV_API_CALL nv_dma_release_sgt\n")
            + function(gem, "struct drm_gem_object*\nnv_drm_gem_prime_import_sg_table("))


def syncobj():
    fence = ROOT / "kernel-open/nvidia-drm/nvidia-drm-fence.c"
    return (function(fence, "int nv_drm_semsurf_fence_wait_ioctl(")
            + function(fence, "int nv_drm_semsurf_export_to_syncobj_point_ioctl("))


def flips():
    drm = ROOT / "kernel-open/nvidia-drm"
    modeset = drm / "nvidia-drm-modeset.c"
    header = (drm / "nvidia-drm-crtc.h").read_text()
    return (section(header, "struct nv_drm_flip {", "\n};") + "\n};\n"
            + section(header, "static inline void nv_drm_crtc_enqueue_flip",
                      "void nv_drm_enumerate_crtcs_and_planes")
            + function(modeset, "static int\nnv_drm_atomic_apply_modeset_config(")
            + function(modeset, "static void __nv_drm_handle_flip_event(")
            + function(modeset, "int nv_drm_atomic_commit("))


def mapper():
    path = RM / "kernel/gpu/mem_mgr/mem_mapper.c"
    return function(path, "    pMemoryMapper->pWorkerParams = portMemAllocNonPaged(")


def events():
    path = RM / "kernel/rmapi/event_notification.c"
    text = path.read_text()
    return ("static void init_event(EVENTNOTIFICATION *EventNotify, int NotifyIndex) {\n"
            + section(text, "    EventNotify->bNonStallIntrEvent =", "    // strip the upper bits")
            + "}\n"
            + section(text, "static void _gpuEngineEventNotificationListLockPreemptible",
                    "static NV_STATUS _gpuEngineEventNotificationListNotify")
            + function(path, "NV_STATUS unregisterEventNotificationWithData\n"))


def ce():
    folder = RM / "kernel/gpu/mem_mgr"
    text = (folder / "mem_utils.c").read_text().split("\n_memmgrMemUtilsScrubInitRegisterCallback\n", 1)[1]
    return (section(text, "    // Register callback", "\n}\n") + "\n}\n"
            + function(folder / "ce_utils.c", "void\nceutilsDestruct_IMPL\n"))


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
                                     ("events", events, ["-pthread"]),
                                     ("ce", ce, []),
                                     ("mapper", mapper, []),
                                     ("flips", flips, []),
                                     ("prime", prime, []),
                                     ("imports", imports, []),
                                     ("display", display, []),
                                     ("display", display, ["-DNV_DRM_MODESET_LOCK_ALL_END_ARGUMENT_COUNT=3"]),
                                     ("timers", timers, []),
                                     ("lut", lut, []),
                                     ("hotplug", hotplug, ["-pthread"]),
                                     ("syncobj", syncobj, []),
                                     ("syncobj", syncobj, ["-DNV_DMA_FENCE_CHAIN_ALLOC_PRESENT"]),
                                     ("pressure", pressure, ["-DNV_PRESSURE_COUNTERS=0"]),
                                     ("pressure", pressure, ["-DNV_PRESSURE_COUNTERS=1"]),
                                     ("retries", retries, []),
                                     ("counters", counters, ["-DNV_PRESSURE_COUNTERS=1", "-pthread"]),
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
                failed |= subprocess.run([exe], timeout=60).returncode != 0
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
