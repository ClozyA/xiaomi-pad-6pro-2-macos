# 补丁适配记录

[返回主报告](README.md) · [固定位置](pins.md)

## 设备仓库对核心及子模块的 20 个补丁

当前树的逐项 `git apply --reverse --check` 全部通过。该检查只说明上下文符合已应用状态。新版 #475 的组件字段尚未写入当前树，0003 与新增字段的冲突需另行处理。表中路径相对 `source/patches/`。

| 补丁 | 涉及文件（最多列三项） | 26C91 处理 |
|---|---|---|
| `unixnu/0001-ramdisk-find-fat-in-initrd.patch` | `package/UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.c` | 保留 initrd 内 FAT 定位，验证 v4 与分块 ramdisk |
| `unixnu/0002-fileset-ref-stub-sleep-hook.patch` | `scripts/build-fileset-release-reference.py` | 保留休眠引用桩，检查 RELEASE 符号 |
| `unixnu/0003-adreno740-liuqin-sm8475.patch` | `components.toml` | 与 #475 同改 Adreno740 元数据。保留移除 Sm8550Platform 的语义，更新正反向检查上下文 |
| `unixnu/0004-rust-pac-rewrite-outlined-x28.patch` | `scripts/rust-pac-rewrite.py, scripts/test-rust-pac-rewrite.py` | 保留当前 Rust 重写与配套测试。对 PR 基线及 main 均无法直接正用或反查 |
| `unixnu/0006-make-root-policies-openssl-prefix.patch` | `scripts/make-root-policies.py` | 保留 OpenSSL 前缀适配，重建三卷策略 |
| `unixnu/0007-xnu-headers-from-local-archive.patch` | `scripts/prepare-xnu-source.py` | 保留本地头文件输入并检查 XNU 修订 |
| `unixnu/0008-linux-arm64e-kernel-flags.patch` | `scripts/unixnu/kernel.py` | 保留 Linux arm64e 编译选项，单独测工具链 |
| `unixnu/0009-session-restorer-no-apps.patch` | `scripts/session-restorer/unixnu-session-restorer.m` | 回归首次登录及重新登录时的应用恢复 |
| `unixnu/0010-gpu-shared-space-client.patch` | `drivers/Adreno740/NativeAdrenoAccelerator.cpp` | 保留 Adreno 730 共享空间客户端，检查 GPU 上下文 |
| `unixnu/0011-wifi-tool-applications.patch` | `scripts/build-boot-runtime.py` | 回归 Wi-Fi 附加包中的 MiPadTools 安装与启动 |
| `gopframebuffer/0001-landscape-on-portrait-panel.patch` | `NativeLegacyDisplay.cpp, NativeLegacyRequest.h` | 复核旋转、屏幕几何和触点 |
| `gopframebuffer/0002-frames-for-a-gpu-driver.patch` | `NativeGOPPresenter.cpp` | 验证 IOSurface 帧交接 |
| `gopframebuffer/0003-hold-the-start-screen.patch` | `NativeLegacyDisplay.cpp` | 检查启动图到桌面交接 |
| `gopframebuffer/0004-fixed-software-refresh.patch` | `NativeLegacyDisplay.cpp` | 回归固定刷新率和帧时序 |
| `gopframebuffer/0005-wait-for-the-gpu-before-a-copy.patch` | `NativeLegacyDisplay.cpp` | 核对 GPU 完成与 CPU 复制等待 |
| `adrenometal/0001-ir3-debug-boot-arg.patch` | `NativeAdrenoMetalPlugin.mm` | 保留 m2v 后备和调试参数 |
| `adrenometal/0002-turn-landscape-frames.patch` | `GpuScanoutClient.h, GpuScanoutPresenter.h, shaders/scanout_convert.ll` | 复核后备渲染的横屏旋转 |
| `applekeystorestate/0001-securetoken.patch` | `NativeKeyStoreEvents.cpp, NativeKeyStoreSecureToken.h` | 锁定原子模块后验证登录、密码、钥匙串和升级后身份。补丁一处提及 26C91 不能替代整体验证 |
| `armdtplatform/0001-fix-power-give-USB-host-devices-their-hardware-power.patch` | `ArmDTPlatform.cpp, ArmDTPowerTree.h, README.md 等` | 复核 USB 主机供电声明和设备枚举 |
| `darwinboot/0001-no-square-at-the-kernel-entry.patch` | `DarwinBootPkg/Driver/DarwinBoot.c` | 保留早期显示交接，检查开机画面 |

## liuqin 的 XNU 补丁顺序

以 733ec93 上的 `unixnu.patches.plan` 解析两个 profile，得到了相同的路径序列。将 222 个补丁按顺序逐个应用到 ac9718fb1af6 的独立干净副本，222 个成功。下面的序号是全序列中的位置。每项通过仅指补丁成功应用。

| 顺序 | 来自 source 的补丁 | 涉及文件（最多三项） | 26C91 专项复核 |
|---:|---|---|---|
| 91 | `soc/sm8475/patches/xnu-12377/sheng-platform-power.patch` | `bsd/kern/bsd_init.c` | 保留电源路径，回归待机、触摸唤醒和 USB 供电 |
| 92 | `soc/sm8475/patches/xnu-12377/native-smp-secondary.patch` | `osfmk/arm64/start.s` | 保留 SM8475 拓扑，验证多核启动、调度及大小核迁移 |
| 93 | `soc/sm8475/patches/xnu-12377/timers-avoid-trapped-physical-timer.patch` | `osfmk/arm64/machine_routines.c` | 检查时钟单调性、休眠恢复和超时 |
| 175 | `patches/xnu-12377/linux-clang-ptrauth-auth-null.patch` | `libkern/os/base.h, iokit/IOKit/IOCircularDataQueueImplementation.h` | 保留跨平台工具链差异，分别验证 Darwin 与 Linux 编译条件 |
| 176 | `patches/xnu-12377/zzye-sheng-cpu-idle.patch` | `osfmk/kern/processor.c` | 保留电源路径，回归待机、触摸唤醒和 USB 供电 |
| 177 | `patches/xnu-12377/zzyf-sheng-amp.patch` | `osfmk/kern/sched_clutch.c, pexpert/pexpert/arm64/BCM2837.h` | 保留 SM8475 拓扑，验证多核启动、调度及大小核迁移 |
| 178 | `patches/xnu-12377/source-storage-runtime.patch` | `bsd/kern/bsd_init.c` | 启动必需。按新三卷和块表验证挂载、只读根与 Data 持久化 |
| 179 | `patches/xnu-12377/zzzz-sheng-ipados27-bringup.patch` | `bsd/kern/bsd_init.c, bsd/kern/kern_exec.c, bsd/kern/kern_exit.c 等` | 保留共享初始化顺序，核实 macOS 分支和 BSD 启动 |
| 180 | `patches/xnu-12377/vmwait-dyld-pager-source-release.patch` | `osfmk/vm/vm_dyld_pager.c` | 核对新版共享缓存、缺页与内存压力下的启动 |
| 181 | `patches/xnu-12377/zzzzzz-sheng-latency-trace.patch` | `osfmk/kern/exception.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 182 | `patches/xnu-12377/zzzzzzzz-sheng-exit-latency.patch` | `bsd/kern/kern_exit.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 183 | `patches/xnu-12377/zzzzzzzzz-sheng-unnest-trace.patch` | `bsd/vm/vm_unix.c` | 核对共享区回收、异常回溯与日志开关 |
| 184 | `patches/xnu-12377/sheng-wifi-launchd-cache.patch` | `bsd/kern/kern_exec.c` | 校验服务注册与新版 launchd，复查 Wi-Fi 和定位服务启动 |
| 185 | `patches/xnu-12377/sheng-bluetooth-runtime.patch` | `bsd/kern/kern_exec.c` | 核对新版蓝牙服务、启动路径及异常退出，不能直接沿用旧用户态布局 |
| 186 | `patches/xnu-12377/sheng-main-thread-profile.patch` | `osfmk/arm64/sleh.c, osfmk/ipc/mach_msg.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 187 | `patches/xnu-12377/sheng-cache-input-diagnostic.patch` | `osfmk/kern/exception.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 188 | `patches/xnu-12377/sheng-bluetooth-exit-diagnostic.patch` | `bsd/kern/kern_exit.c, osfmk/kern/exception.c` | 核对新版蓝牙服务、启动路径及异常退出，不能直接沿用旧用户态布局 |
| 189 | `patches/xnu-12377/zzzzzzzzzz-sheng-sigp-reinit-assert.patch` | `osfmk/arm/cpu_common.c` | 复查多核初始化和唤醒后的断言及日志 |
| 190 | `patches/xnu-12377/sheng-appsync-runtime.patch` | `bsd/kern/kern_exec.c` | 检查条件编译和运行时选择。保持 macOS 目标，勿启用 iPadOS 专用路径 |
| 191 | `patches/xnu-12377/sheng-appsync-user-trust.patch` | `bsd/kern/appsync_trust.inc, bsd/kern/kern_exec.c, bsd/kern/kern_trustcache.c 等` | 检查条件编译和运行时选择。保持 macOS 目标，勿启用 iPadOS 专用路径 |
| 192 | `patches/xnu-12377/zzzzzzzzzzz-sheng-edge-matrix.patch` | `osfmk/kern/sched_clutch.c` | 保留 SM8475 拓扑，验证多核启动、调度及大小核迁移 |
| 193 | `patches/xnu-12377/sheng-edge-prime-cpu.patch` | `osfmk/kern/processor.c, osfmk/kern/sched_clutch.c, osfmk/kern/sched_prim.c 等` | 保留 SM8475 拓扑，验证多核启动、调度及大小核迁移 |
| 194 | `patches/xnu-12377/zzzzzz-sheng-bsd-checkpoints.patch` | `bsd/kern/bsd_init.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 195 | `patches/xnu-12377/sheng-bootstrap-checkpoints.patch` | `osfmk/kern/startup.c, bsd/kern/bsd_init.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 196 | `patches/xnu-12377/sheng-headless-startup-checkpoints.patch` | `osfmk/kern/boot_progress.h, bsd/kern/kern_exec.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 197 | `patches/xnu-12377/sheng-startup-failure-log.patch` | `bsd/kern/kern_exec.c, osfmk/kern/debug.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 198 | `patches/xnu-12377/sheng-process-exit-log.patch` | `bsd/kern/kern_exit.c` | 保留诊断，复核新进程名、启动阶段和开销 |
| 199 | `patches/xnu-12377/sheng-platform-sleep.patch` | `osfmk/arm64/cpu.c, osfmk/arm/cpu_common.c, iokit/Kernel/IOPMrootDomain.cpp` | 保留电源路径，回归待机、触摸唤醒和 USB 供电 |
| 200 | `patches/xnu-12377/sheng-psci-idle.patch` | `osfmk/arm64/cpu.c` | 保留电源路径，回归待机、触摸唤醒和 USB 供电 |
| 201 | `patches/xnu-12377/sheng-cpu-sched-ccidx.patch` | `osfmk/kern/sched_prim.c, osfmk/kern/sched_rt.c` | 保留 SM8475 拓扑，验证多核启动、调度及大小核迁移 |
| 202 | `patches/xnu-12377/sheng-tmp-dyld-initial-page-workaround.patch` | `bsd/kern/mach_loader.c` | Beta 临时兼容项。用新 dyld 做独立对照，未证实需要前不视作正式版必需 |
| 203 | `patches/xnu-12377/liuqin-desktop-diag.patch` | `bsd/kern/bsd_init.c, bsd/kern/kern_exit.c, bsd/kern/kern_exec.c 等` | 检查桌面初始化、网络注册顺序与诊断日志 |
| 204 | `patches/xnu-12377/liuqin-release-reference-sleh-decl.patch` | `osfmk/arm64/sleh.c` | 检查 RELEASE 符号、头文件与链接，复跑引用构建 |
| 205 | `patches/xnu-12377/liuqin-macos-work-interval-policy.patch` | `bsd/kern/kern_priv.c` | 复核调度接口、线程组释放、窗口服务和音视频负载 |
| 206 | `patches/xnu-12377/liuqin-macos-work-interval-create.patch` | `bsd/kern/sys_work_interval.c` | 复核调度接口、线程组释放、窗口服务和音视频负载 |
| 207 | `patches/xnu-12377/liuqin-macos-work-interval-group.patch` | `osfmk/kern/work_interval.c` | 复核调度接口、线程组释放、窗口服务和音视频负载 |
| 208 | `patches/xnu-12377/liuqin-macos-persona-audit-token.patch` | `bsd/kern/sys_persona.c, bsd/sys/persona.h` | 复核 libsystem_kernel 与身份查询的参数兼容性 |
| 209 | `patches/xnu-12377/liuqin-macos-workloop-discover-only.patch` | `bsd/kern/kern_event.c` | 复核 libdispatch 的 workloop 选项与 kqueue 返回值 |
| 210 | `patches/xnu-12377/liuqin-macos-block-descriptors.patch` | `libkern/libclosure/runtime.cpp, libkern/libkern/Block_private.h` | 优先验证新版内核扩展 Block 描述符、调用和退出 |
| 211 | `patches/xnu-12377/liuqin-macos-clofork.patch` | `bsd/kern/k27_fd_clofork.h, bsd/kern/kern_descrip.c, bsd/sys/fcntl.h 等` | 回归文件描述符继承、派生进程、文件系统调用 |
| 212 | `patches/xnu-12377/liuqin-macos-unnest-backtrace.patch` | `bsd/vm/vm_unix.c` | 核对共享区回收、异常回溯与日志开关 |
| 213 | `patches/xnu-12377/liuqin-macos-frame-records.patch` | `osfmk/arm64/sleh.c` | 核对内核栈帧、诊断和异常回溯 |
| 214 | `patches/xnu-12377/liuqin-macos-footprint-suspend.patch` | `bsd/vm/vm_unix.c` | 进程挂起与恢复时复查内存统计 |
| 215 | `patches/xnu-12377/liuqin-macos-inner-shareable.patch` | `osfmk/arm64/proc_reg.h` | 保留 SM8475 一致性设置，复查多核、GPU 和 I/O 压力 |
| 216 | `patches/xnu-12377/liuqin-macos-shared-auth-cache.patch` | `bsd/vm/vm_unix.c, osfmk/vm/vm_shared_region.c` | 验证共享缓存的装载、共享和进程切换，保留现有完整性检查 |
| 217 | `patches/xnu-12377/liuqin-macos-kernel-options.patch` | `bsd/kern/kern_sysctl.c, config/MASTER.arm64.bcm2837, iokit/conf/Makefile.template 等` | 核对内核选项、用户态查询及导出值 |
| 218 | `patches/xnu-12377/liuqin-macos-swap-budget.patch` | `osfmk/vm/vm_compressor.c, osfmk/vm/vm_compressor_backing_store.c, osfmk/vm/vm_compressor_kva_policy.h 等` | 压测压缩器、交换文件预算和内存压力恢复 |
| 219 | `patches/xnu-12377/liuqin-macos-host-vm-stats-revision.patch` | `osfmk/kern/host.c` | 运行 vm_stat、top，确认监控服务无统计长度异常 |
| 220 | `patches/xnu-12377/liuqin-macos-outside-probe.patch` | `osfmk/arm64/machine_routines.c` | 保留 SM8475 内存窗口及外侧保留区，复查 12 GB 地址覆盖 |
| 221 | `patches/xnu-12377/liuqin-macos-necp-signing-identifier.patch` | `bsd/net/necp.c` | 检查网络策略接口和联网进程行为 |
| 222 | `patches/xnu-12377/liuqin-macos-boot-screen.patch` | `osfmk/console/video_console.c, bsd/kern/kern_exec.c` | 核对启动画面交接、锁屏和第一次桌面刷新 |

## 同一序列中的核心文件

以下是另外 171 项，路径相对 `UniXNU/`。共同判断为可在固定 XNU 源码上沿用，仍需编译、真实预链接和运行时验证。新 profile 的符号链接解析到旧目录，因此旧目录名出现在此表中符合预期。首次迁移不要混入 main 的系列改组。

| 顺序 | 实际补丁路径 | 涉及文件（最多三项） |
|---:|---|---|
| 1 | `patches/xnu-12377/bcm2837-machine-config.patch` | `config/MASTER.arm64.bcm2837, makedefs/MakeInc.def, osfmk/arm64/proc_reg.h 等` |
| 2 | `patches/xnu-12377/local-availability.patch` | `bsd/sys/make_symbol_aliasing.sh` |
| 3 | `patches/xnu-12377/cxx-flag-dependencies.patch` | `bsd/conf/Makefile.template, iokit/conf/Makefile.template, libkern/conf/Makefile.template 等` |
| 4 | `patches/xnu-12377/external-archive-dependencies.patch` | `makedefs/MakeInc.kernel` |
| 5 | `patches/xnu-12377/public-entitlements-header.patch` | `EXTERNAL_HEADERS/CoreEntitlements/CoreEntitlements.h, bsd/kern/kern_exec.c, bsd/net/necp_client.c` |
| 6 | `patches/xnu-12377/apple-only-cpu-tunables.patch` | `osfmk/arm64/start.s` |
| 7 | `patches/xnu-12377/non-apple-cache-monitor.patch` | `osfmk/arm64/arm_vm_init.c, osfmk/arm64/caches_asm.s` |
| 8 | `patches/xnu-12377/native-4k-bootstrap-capacity.patch` | `osfmk/arm/pmap/pmap.h, osfmk/arm64/genassym.c, osfmk/arm64/start.s` |
| 9 | `patches/xnu-12377/native-dt-panic-region.patch` | `pexpert/arm/pe_init.c` |
| 10 | `patches/xnu-12377/armvirt-platform-personality.patch` | `iokit/KernelConfigTables.cpp` |
| 11 | `patches/xnu-12377/native-aes-personality.patch` | `iokit/KernelConfigTables.cpp` |
| 12 | `patches/xnu-12377/null-root-media.patch` | `iokit/Kernel/IOService.cpp` |
| 13 | `patches/xnu-12377/zzx-pmap-sync-64bit-pa.patch` | `osfmk/arm/pmap/pmap.c, osfmk/arm64/sptm/pmap/pmap.c` |
| 14 | `patches/xnu-12377/native-quiet-managed-page-report.patch` | `iokit/Kernel/IOMemoryDescriptor.cpp` |
| 15 | `patches/xnu-12377/native-priv-work-interval.patch` | `bsd/kern/kern_priv.c` |
| 16 | `patches/xnu-12377/native-work-interval-instance.patch` | `bsd/kern/sys_work_interval.c` |
| 17 | `patches/xnu-12377/native-work-interval-soft-fail.patch` | `osfmk/kern/work_interval.c` |
| 18 | `patches/xnu-12377/kernel-sdk-root.patch` | `makedefs/MakeInc.def` |
| 19 | `patches/xnu-12377/source-machine-layer.patch` | `config/MASTER, osfmk/conf/files.arm64` |
| 20 | `patches/xnu-12377/native-pac-keys.patch` | `osfmk/arm/machine_routines_apple.c, osfmk/arm64/machine_routines_asm.s, osfmk/arm64/pac_asm.h 等` |
| 21 | `patches/xnu-12377/native-pac-arm64-user-jop.patch` | `osfmk/arm64/locore.s` |
| 22 | `patches/xnu-12377/native-at-par-sync.patch` | `osfmk/arm64/machine_routines_asm.s` |
| 23 | `patches/xnu-12377/public-entitlements-v2-header.patch` | `EXTERNAL_HEADERS/CoreEntitlements/V2/API.h, EXTERNAL_HEADERS/CoreEntitlements/V2/Kernel.h` |
| 24 | `patches/xnu-12377/no-apple-cpu-counters.patch` | `config/MASTER.arm64.bcm2837, pexpert/pexpert/arm64/BCM2837.h` |
| 25 | `patches/xnu-12377/apple-only-core-type.patch` | `pexpert/pexpert/arm64/apple_arm64_cpu.h` |
| 26 | `patches/xnu-12377/public-pmap-sart.patch` | `osfmk/arm/pmap/pmap.c` |
| 27 | `patches/xnu-12377/public-pmap-without-monitor.patch` | `osfmk/arm/pmap/pmap.c` |
| 28 | `patches/xnu-12377/optional-kernel-support-archive.patch` | `makedefs/MakeInc.def` |
| 29 | `patches/xnu-12377/public-missing-definitions.patch` | `osfmk/arm/machine_routines_common.c, osfmk/arm/pmap/pmap.c` |
| 30 | `patches/xnu-12377/source-corecrypto14-bootstrap.patch` | `osfmk/prng/prng_random.c` |
| 31 | `patches/xnu-12377/source-pthread-bootstrap.patch` | `bsd/kern/source_pthread_bootstrap.c` |
| 32 | `patches/xnu-12377/native-arm-pan.patch` | `pexpert/pexpert/arm64/BCM2837.h` |
| 33 | `patches/xnu-12377/mockfs-intermediate-lookup.patch` | `bsd/miscfs/mockfs/mockfs_vnops.c` |
| 34 | `patches/xnu-12377/mockfs-memory-device-width.patch` | `bsd/miscfs/mockfs/mockfs_vfsops.c` |
| 35 | `patches/xnu-12377/mockfs-statfs.patch` | `bsd/miscfs/mockfs/mockfs_vfsops.c` |
| 36 | `patches/xnu-12377/mockfs-test-file.patch` | `bsd/miscfs/mockfs/mockfs_fsnode.c, bsd/miscfs/mockfs/mockfs_fsnode.h, bsd/miscfs/mockfs/mockfs_vfsops.c 等` |
| 37 | `patches/xnu-12377/mockfs-typed-allocation.patch` | `bsd/miscfs/mockfs/mockfs_fsnode.c` |
| 38 | `patches/xnu-12377/native-lookup-trace.patch` | `bsd/vfs/vfs_lookup.c` |
| 39 | `patches/xnu-12377/native-union-getattrlistbulk.patch` | `bsd/vfs/vfs_attrlist.c` |
| 40 | `patches/xnu-12377/native-union-lower-directory.patch` | `bsd/vfs/vfs_lookup.c` |
| 41 | `patches/xnu-12377/native-union-statfs-fsid.patch` | `bsd/vfs/vfs_syscalls.c, bsd/vfs/vfs_vnops.c, bsd/vfs/vfs_attrlist.c` |
| 42 | `patches/xnu-12377/native-work-interval-trace.patch` | `bsd/kern/sys_work_interval.c` |
| 43 | `patches/xnu-12377/offline-component-load-probes.patch` | `bsd/kern/bsd_init.c, iokit/Kernel/IOUserClient.cpp` |
| 44 | `patches/xnu-12377/offline-legacy-start.patch` | `bsd/kern/bsd_init.c` |
| 45 | `patches/xnu-12377/offline-native-gpu-broker.patch` | `bsd/kern/bsd_init.c` |
| 46 | `patches/xnu-12377/offline-owner-boot-manifest.patch` | `iokit/bsddev/IOKitBSDInit.cpp` |
| 47 | `patches/xnu-12377/offline-owner-cache-carrier.patch` | `bsd/vm/vm_unix.c` |
| 48 | `patches/xnu-12377/offline-owner-root-binding-audit.patch` | `bsd/kern/bsd_init.c` |
| 49 | `patches/xnu-12377/offline-owner-root-crypto-probe.patch` | `bsd/kern/bsd_init.c` |
| 50 | `patches/xnu-12377/offline-owner-z-air-init.patch` | `bsd/kern/kern_exec.c` |
| 51 | `patches/xnu-12377/zzw-native-adreno-sandbox-grant.patch` | `iokit/Kernel/IOUserClient.cpp` |
| 52 | `patches/xnu-12377/zzwb-native-sandbox-grant-set-properties.patch` | `iokit/Kernel/IOUserClient.cpp` |
| 53 | `patches/xnu-12377/zzyc-owner-skip-launch-constraints.patch` | `security/mac_process.c` |
| 54 | `patches/xnu-12377/native-4k-user-abi.patch` | `bsd/kern/mach_loader.c, osfmk/arm/arm_init.c, osfmk/arm/commpage/commpage.c 等` |
| 55 | `patches/xnu-12377/native-4k-signature-hash-cache.patch` | `bsd/kern/ubc_subr.c, bsd/sys/ubc_internal.h` |
| 56 | `patches/xnu-12377/native-4k-shared-region-slide.patch` | `osfmk/vm/vm_shared_region_internal.h, osfmk/vm/vm_shared_region.c, osfmk/vm/vm_shared_region_pager.c` |
| 57 | `patches/xnu-12377/native-text-fixup.patch` | `bsd/kern/ubc_subr.c, osfmk/vm/vm_fault.c, osfmk/vm/vm_protos.h` |
| 58 | `patches/xnu-12377/non-apple-iommu-bootstrap.patch` | `osfmk/arm/pmap/pmap.c` |
| 59 | `patches/xnu-12377/offline-owner-systemos-mount.patch` | `bsd/kern/kern_exec.c` |
| 60 | `patches/xnu-12377/zzy-native-gpu-addon-mount.patch` | `bsd/kern/kern_exec.c, bsd/miscfs/bindfs/bind_vfsops.c, bsd/miscfs/bindfs/bind_vnops.c 等` |
| 61 | `patches/xnu-12377/zzy-staged-system-apps.patch` | `bsd/kern/kern_exec.c` |
| 62 | `patches/xnu-12377/zzyb-native-cryptex-os-view.patch` | `bsd/kern/kern_exec.c` |
| 63 | `patches/xnu-12377/arm64e-threaded-starts.patch` | `makedefs/MakeInc.def` |
| 64 | `patches/xnu-12377/native-security-init.patch` | `libkern/c++/OSKext.cpp` |
| 65 | `patches/xnu-12377/trustcache-runtime-layout.patch` | `bsd/kern/kern_trustcache.c` |
| 66 | `patches/xnu-12377/fileset-unmapped-call.patch` | `osfmk/kern/debug.c` |
| 67 | `patches/xnu-12377/native-4k-block-split.patch` | `osfmk/arm64/arm_vm_init.c` |
| 68 | `patches/xnu-12377/native-rodata-segment.patch` | `osfmk/arm64/arm_vm_init.c` |
| 69 | `patches/xnu-12377/native-modload-lock-order.patch` | `libkern/c++/OSKext.cpp, libkern/c++/OSMetaClass.cpp` |
| 70 | `patches/xnu-12377/native-union-readdir-eof.patch` | `bsd/vfs/vfs_syscalls.c` |
| 71 | `patches/xnu-12377/arm64-ccidx-cache-info.patch` | `osfmk/arm/cpuid.c` |
| 72 | `patches/xnu-12377/arm64-pmap-remove-batch.patch` | `osfmk/arm/pmap/pmap.c` |
| 73 | `patches/xnu-12377/arm64e-workloop-active-eventsource.patch` | `iokit/Kernel/IOWorkLoop.cpp` |
| 74 | `patches/xnu-12377/arm64-hotpath-cache-idle.patch` | `osfmk/arm/arm_init.c, osfmk/arm/caches_internal.h, osfmk/arm/caches.c 等` |
| 75 | `patches/xnu-12377/arm64-memorystatus-idle-warn.patch` | `bsd/sys/kern_memorystatus.h, bsd/sys/kern_memorystatus_notify.h, bsd/kern/kern_memorystatus_notify.c 等` |
| 76 | `patches/xnu-12377/arm64-ui-critical-tg-ageout.patch` | `osfmk/kern/thread_group.h, osfmk/kern/thread_group.c, osfmk/kern/work_interval.c 等` |
| 77 | `patches/xnu-12377/arm64-bcm2837-16k-option.patch` | `makedefs/MakeInc.def, pexpert/pexpert/arm64/BCM2837.h, osfmk/arm64/start.s 等` |
| 78 | `patches/xnu-12377/bindfs-stable-fsid-uuid-and-ls-store-persist.patch` | `bsd/miscfs/bindfs/bind_vfsops.c` |
| 79 | `patches/xnu-12377/native-wifi-association-event.patch` | `bsd/kern/kern_event.c` |
| 80 | `patches/xnu-12377/native-non-cprotect-compat.patch` | `bsd/vfs/vfs_vnops.c, bsd/kern/kern_descrip.c, bsd/vfs/vfs_attrlist.c` |
| 81 | `patches/xnu-12377/native-ktrace-bg-policy.patch` | `bsd/kern/kern_ktrace.c` |
| 82 | `patches/xnu-12377/arm64-connectivity-tg-isolation.patch` | `bsd/kern/kern_exec.c, osfmk/kern/coalition.c, osfmk/kern/task.c 等` |
| 83 | `patches/xnu-12377/arm64-user-ssbs-default.patch` | `osfmk/arm/commpage/commpage.c, osfmk/arm64/status.c` |
| 84 | `patches/xnu-12377/arm64-commpage-crypto-from-isar0.patch` | `osfmk/arm/commpage/commpage.c` |
| 85 | `patches/xnu-12377/necp-signing-id-without-appid.patch` | `bsd/net/necp.c` |
| 86 | `patches/xnu-12377/iokit-platform-serial-string.patch` | `iokit/Kernel/IOPlatformExpert.cpp` |
| 87 | `patches/xnu-12377/shutdown-initproc-fault-and-proc-rele-guard.patch` | `bsd/kern/kern_exit.c, bsd/kern/kern_shutdown.c` |
| 88 | `patches/xnu-12377/arm-save-panic-info-null-guard.patch` | `osfmk/arm/model_dep.c` |
| 89 | `patches/xnu-12377/pe-nested-panic-null-info.patch` | `pexpert/arm/pe_init.c` |
| 90 | `patches/xnu-12377/arm64-aff2-mpidr-and-16cpus.patch` | `osfmk/arm64/machine_routines.c, osfmk/arm64/start.s, pexpert/pexpert/arm64/board_config.h` |
| 94 | `patches/xnu-12377/zzz-boot-progress.patch` | `bsd/kern/bsd_init.c, bsd/kern/kern_exec.c, bsd/kern/kern_exit.c 等` |
| 95 | `patches/xnu-12377/darwin26-syscalls.patch` | `bsd/kern/kern_aio.c, bsd/kern/kern_descrip.c, bsd/kern/sys_pipe.c 等` |
| 96 | `patches/xnu-12377/darwin26-kpi.patch` | `bsd/kern/kern_codesigning.c, bsd/kern/kern_cs.c, bsd/kern/kern_proc.c 等` |
| 97 | `patches/xnu-12377/darwin26-launch-constraint-kpi.patch` | `bsd/kern/kern_cs.c, bsd/kern/kern_exec.c, bsd/sys/codesign.h 等` |
| 98 | `patches/xnu-12377/darwin26-shared-region.patch` | `bsd/vm/vm_unix.c` |
| 99 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-machine-config.patch` | `config/MASTER.arm64.bcm2837` |
| 100 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-disable-ios-cs-enforcement.patch` | `config/MASTER.arm64.bcm2837` |
| 101 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-perf-strip-dev-overhead.patch` | `config/MASTER.arm64.bcm2837, osfmk/kern/zalloc.c` |
| 102 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-target-kernel.patch` | `bsd/kern/syscalls.master, bsd/sys/mman.h, osfmk/vm/vm_compressor.c 等` |
| 103 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-darwin26-kpi.patch` | `bsd/kern/kern_codesigning.c, bsd/net/kpi_interface.c, bsd/sys/code_signing.h 等` |
| 104 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-owner-data-firmlinks.patch` | `bsd/kern/kern_exec.c, bsd/vfs/vfs_lookup.c` |
| 105 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-shared-region-size.patch` | `osfmk/mach/shared_region.h` |
| 106 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-verbose-text-console.patch` | `osfmk/console/serial_console.c, pexpert/arm/pe_init.c` |
| 107 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-user-address-space.patch` | `osfmk/mach/arm/vm_param.h, osfmk/arm/pmap/pmap.c` |
| 108 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-union-one-volume.patch` | `bsd/vfs/vfs_subr.c, bsd/vfs/vfs_syscalls.c, bsd/vfs/vfs_vnops.c 等` |
| 109 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-union-shutdown.patch` | `bsd/vfs/vfs_subr.c` |
| 110 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-kqworkloop-limits.patch` | `bsd/kern/kern_proc.c` |
| 111 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-exec-log.patch` | `bsd/kern/kern_exec.c, bsd/kern/kern_exit.c` |
| 112 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-apfs-boot-shim.patch` | `bsd/kern/kern_exec.c` |
| 113 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-read-only-system-volume.patch` | `bsd/kern/kern_newsysctl.c, bsd/kern/kern_exec.c` |
| 114 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-rw-held-report.patch` | `osfmk/kern/thread_act.c` |
| 115 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-end-rename-swap.patch` | `security/mac_policy.h, security/mac_framework.h, security/mac_vfs.c 等` |
| 116 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-service-port-derive-check.patch` | `security/mac_policy.h, security/mac_mach_internal.h, security/mac_process.c 等` |
| 117 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-gpu-bundles.patch` | `bsd/kern/kern_exec.c` |
| 118 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-owner-root-authenticated-open.patch` | `bsd/vfs/vfs_syscalls.c` |
| 119 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-hardware-volume.patch` | `bsd/kern/kern_exec.c` |
| 120 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-droidvm-k27-parity.patch` | `bsd/kern/kern_exec.c, bsd/kern/kern_exit.c, bsd/kern/kern_mman.c 等` |
| 121 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-app-cryptex.patch` | `bsd/kern/kern_exec.c` |
| 122 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-vm-volume.patch` | `bsd/kern/kern_exec.c` |
| 123 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-addon-sbin.patch` | `bsd/kern/kern_exec.c` |
| 124 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/window-memory-excluded-ranges.patch` | `bsd/vm/vm_unix.c, osfmk/arm/pmap/pmap.c, osfmk/arm/pmap/pmap.h 等` |
| 125 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/xnuconfig-macos-memorystatus-policy.patch` | `bsd/kern/kern_memorystatus.c, bsd/kern/kern_memorystatus_policy.c` |
| 126 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/xnuconfig-work-interval-counters.patch` | `bsd/kern/sys_work_interval.c` |
| 127 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/xnuconfig-timebase-trap-count.patch` | `bsd/dev/arm64/sysctl.c, osfmk/arm64/sleh.c` |
| 128 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/vfs-union-readdir-report.patch` | `bsd/vfs/vfs_syscalls.c` |
| 129 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/vfs-union-below-walk.patch` | `bsd/vfs/vfs_lookup.c` |
| 130 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/vmwait-vnode-pager-peek-name.patch` | `bsd/vm/vnode_pager.c, osfmk/vm/vm_protos_internal.h` |
| 131 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/kperf-timebase-scale-no-division.patch` | `osfmk/arm64/machine_routines.c, pexpert/arm/pe_identify_machine.c` |
| 132 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/kperf-static-if-builtin-args.patch` | `osfmk/kern/static_if_common.c` |
| 133 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-native4k-stats.patch` | `bsd/kern/ubc_subr.c, bsd/sys/ubc_internal.h` |
| 134 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/payload-boot-memory-report.patch` | `bsd/kern/kern_sysctl.c, osfmk/arm64/machine_routines.c` |
| 135 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/payload-addon-release.patch` | `bsd/kern/kern_exec.c, osfmk/arm64/machine_routines.c` |
| 136 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-native4k-parallel.patch` | `bsd/kern/ubc_subr.c` |
| 137 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/gpubundle-system-extensions-view.patch` | `bsd/kern/kern_exec.c, bsd/miscfs/bindfs/bindfs.h, bsd/miscfs/bindfs/bind_vfsops.c 等` |
| 138 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/timebase-user-scaled-read.patch` | `osfmk/arm64/machine_routines.c, osfmk/vm/vm_fault.c` |
| 139 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-native4k-lazy.patch` | `bsd/kern/mach_loader.c, bsd/kern/ubc_subr.c, bsd/sys/ubc_internal.h 等` |
| 140 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/gpucache-system-shader-cache-view.patch` | `bsd/kern/kern_exec.c` |
| 141 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/payload-radix-root-at-startup.patch` | `osfmk/vm/vm_resident.c` |
| 142 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cssha-digest-time.patch` | `bsd/kern/ubc_subr.c` |
| 143 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/gpupool-device-pager-close.patch` | `iokit/Kernel/IOKitKernelInternal.h, iokit/Kernel/IOMemoryDescriptor.cpp` |
| 144 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/memwired-kc-segment-release.patch` | `osfmk/arm64/arm_vm_init.c, osfmk/arm64/machine_routines.c` |
| 145 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/memwired-booter-size-accounting.patch` | `osfmk/arm/machine_routines_common.c` |
| 146 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/memwired-cs-lazy-page-chunks.patch` | `bsd/kern/ubc_subr.c` |
| 147 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/platform-error-name-address.patch` | `osfmk/arm64/sleh.c` |
| 148 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/window-outside-memory-adoption.patch` | `osfmk/arm/pmap/pmap.c, osfmk/arm/pmap/pmap_data.c, osfmk/arm/pmap/pmap_data.h 等` |
| 149 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/contig-search-report.patch` | `osfmk/vm/vm_resident.c` |
| 150 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/kmem-alloc-failure-report.patch` | `osfmk/vm/vm_kern.c` |
| 151 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-4k-zone-va-budget.patch` | `osfmk/kern/zalloc.c` |
| 152 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-swapin-io-priority.patch` | `osfmk/vm/vm_compressor.c, bsd/vm/vm_unix.c` |
| 153 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-signed-text-revalidation.patch` | `bsd/kern/ubc_subr.c` |
| 154 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-compressed-text-revalidation.patch` | `bsd/kern/ubc_subr.c, bsd/kern/decmpfs.c` |
| 155 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/cshash-timebase-fixup-revalidation.patch` | `bsd/kern/ubc_subr.c` |
| 156 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-addon-applications.patch` | `bsd/kern/kern_exec.c` |
| 157 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-gpu-bundle-stale-dylib-cleanup.patch` | `bsd/kern/kern_exec.c` |
| 158 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-gpu-bundles-sandbox-map.patch` | `security/mac_file.c, security/mac_internal.h, security/mac_vfs.c` |
| 159 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-vmm-present-proc-filter.patch` | `bsd/kern/hvg_sysctl.c` |
| 160 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-corebrightness-physical-blcontrol.patch` | `bsd/kern/hvg_sysctl.c` |
| 161 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/host-vm-stats-count-ratelimit.patch` | `osfmk/kern/host.c` |
| 162 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/xnuconfig-macos-pageout-balance.patch` | `osfmk/vm/vm_pageout.c` |
| 163 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/switch-dyld-shared-region-lazy-cow.patch` | `osfmk/vm/vm_fault.c, osfmk/vm/vm_lazy_cow.h, osfmk/vm/vm_lazy_cow_bounds.h 等` |
| 164 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/switch-memorystatus-clean-warn.patch` | `bsd/kern/kern_memorystatus.c, bsd/kern/kern_memstat_warn.h, bsd/sys/proc_internal.h` |
| 165 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/xnuconfig-macos-idle-compressor.patch` | `osfmk/vm/vm_pageout.c` |
| 166 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-owner-volume-group.patch` | `bsd/kern/kern_exec.c, bsd/vfs/vfs_attrlist.c, bsd/vfs/vfs_subr.c 等` |
| 167 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/iokit-dt-property-miss-report.patch` | `iokit/Kernel/IORegistryEntry.cpp` |
| 168 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/iokit-fairplay-uc-call-report.patch` | `iokit/Kernel/IOUserClient.cpp` |
| 169 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/owner-compat-inject.patch` | `bsd/kern/kern_exec.c, security/mac_base.c` |
| 170 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-locationd-state-deadlock.patch` | `bsd/kern/kern_exec.c` |
| 171 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-jetsam-swap-policy.patch` | `bsd/kern/kern_memorystatus_policy.c, bsd/vm/vm_compressor_backing_file.c, bsd/vm/vm_unix.c 等` |
| 172 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-dyld-16k-image-alignment.patch` | `osfmk/ipc/mach_kernelrpc.c` |
| 173 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-bt-h4-prestop-pac-guard.patch` | `osfmk/arm64/sleh.c` |
| 174 | `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-materialize-library-apple.patch` | `bsd/kern/kern_exec.c, bsd/vfs/vfs_syscalls.c` |

## 未被这条构建链选中

`source/board.toml:42–43` 的四层列表不含 `source/patches/xnu/series` 或 `source/patches/ram-desktop.patch`。不能仅因文件位于 patches 目录就附加进 26C91 序列。此处也不把安装器 Linux 的 APFS 补丁或 MiPadTools 应用补丁计入 XNU。
