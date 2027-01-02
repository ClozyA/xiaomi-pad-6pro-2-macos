# 系统版本引用索引

行号以本次检查时的工作区内容为准，包括未提交文件。表内只列命中位置。操作优先级和无字面量的间接依赖见[主报告](README.md)。

“构建”覆盖两个构建号、27.3 系列版本、Beta IPSW 与三个旧镜像名。“别名”包括 macos 和 macos-27 选择器。“SDK 条件”单列 270300/270301，不决定 IPSW。“摘要或卷”按旧 profile 全长 KC 摘要、镜像摘要和卷 UUID 匹配。“核心”记录固定核心、固件与 XnuPrelink 版本。“构建变量”记录传值和动态文件名。驱动注释、其他机型、SDK 版本、历史记录和单元测试不能批量替换。

范围包括 source 和 UniXNU 已跟踪与未忽略文件、已检出的子模块、项目根目录两个 TM120 入口和部分旧验证工具。排除二进制、缓存、生成树、非本机设备目录与清单、示例、站点数据、归档副本、超过 10 MB 的单文件等。已生成包另见文末。仅按路径命中的二进制策略也在文末列出。

## 设备输入、测试与补丁

| 相对项目根目录 | 类型与行号 |
|---|---|
| `source/.github/workflows/build-tm512-installer.yml` | 构建 182, 187, 192, 194, 265, 269, 275, 288, 293, 347 · 构建变量 293 |
| `source/.github/workflows/macos-lab.yml` | 构建 1, 43, 74 · 别名 179 · 核心 9, 112 · 构建变量 43–44 |
| `source/.github/workflows/porting-record.yml` | 核心 23 |
| `source/board.toml` | 构建 9, 94, 166, 201, 269, 339 |
| `source/configs/liuqin_macos_4k_defconfig` | 构建 1 |
| `source/configs/liuqin_macos_defconfig` | 构建 1 |
| `source/drivers/LiuqinGpu/tests/IOSurfaceModel.h` | 构建 2 |
| `source/drivers/QcaBluetooth/tools/native_macos27.py` | 构建 2, 4, 113 |
| `source/drivers/SoftwareAES/OriginalAESABI.h` | 构建 10 |
| `source/package/BootWatchdogPolicy.c` | 构建 67, 90 |
| `source/package/ShengBattery.cpp` | 构建 121 |
| `source/package/ShengExternalDisplay.cpp` | 构建 5, 717 |
| `source/package/SoftwareAesProbe.cpp` | 构建 4 |
| `source/package/ThermalLevel.h` | 构建 6 |
| `source/package/WifiAwdlCore.h` | 构建 41, 60, 72, 160, 187, 218, 772, 1356, 1537, 1570, 1613 |
| `source/package/WifiLink.h` | 构建 11 |
| `source/package/WifiNet.cpp` | 构建 103, 112, 114, 122, 124, 134, 864 |
| `source/package/WifiScan.h` | 构建 2 |
| `source/package/WifiScanResult.h` | 构建 2 |
| `source/patches/applekeystorestate/0001-securetoken.patch` | 构建 451 |
| `source/patches/unixnu/0003-adreno740-liuqin-sm8475.patch` | 构建 6 |
| `source/patches/xnu-12377/liuqin-macos-clofork.patch` | 构建 3 |
| `source/patches/xnu-12377/liuqin-macos-host-vm-stats-revision.patch` | 构建 4, 6, 10–11, 21 |
| `source/patches/xnu-12377/liuqin-macos-persona-audit-token.patch` | 构建 7, 17 |
| `source/patches/xnu-12377/liuqin-macos-work-interval-create.patch` | 构建 4 |
| `source/patches/xnu-12377/liuqin-macos-workloop-discover-only.patch` | 构建 3 |
| `source/patches/xnu-12377/sheng-tmp-dyld-initial-page-workaround.patch` | 构建 1 |
| `source/porting.toml` | 构建 6–7, 16, 20, 50, 69, 155, 162, 205–206, 235, 238, 276, 315, 343, 352, 372, 383, 385, 398–399, 403, 432, 480, 488, 504, 521, 529, 533, 557, 567 · 别名 28, 531 · 核心 79 |
| `source/scripts/build-liuqin-adreno-kits.py` | 构建变量 238 |
| `source/scripts/build-liuqin-gop-display-27.py` | 构建 25, 29–30, 100 · 构建变量 27–28, 35, 492, 676–677, 830, 895 |
| `source/scripts/build-mac.sh` | 构建 24–25, 31, 152, 226 · 别名 122–123, 129, 137, 200 · 核心 22 · 构建变量 31, 245, 248 |
| `source/scripts/build-qca-bluetooth.py` | 构建变量 20 |
| `source/scripts/build-turnip-metal.py` | 构建 27 |
| `source/scripts/build-userdata-macos.py` | 别名 50, 52, 60 |
| `source/scripts/check-crash-report-log.py` | 构建 57 |
| `source/scripts/check-liuqin.py` | 构建 136, 146 |
| `source/scripts/check-metal-driver.py` | SDK 条件 17 |
| `source/scripts/check-wifi-awdl-host.py` | 构建 517, 531, 990, 1089 |
| `source/scripts/hid-device-26C5035r.json` | 摘要或卷 2 |
| `source/scripts/iosurface-26C5035r.json` | 摘要或卷 2 |
| `source/scripts/legacy-display-26C5035r.json` | 构建 2931 · 摘要或卷 2 |
| `source/scripts/make-installer-pack.py` | 构建 245 |
| `source/scripts/net-ether-26C5035r.json` | 摘要或卷 2 |
| `source/scripts/package.sh` | 构建 13, 90, 92, 95 · 别名 13–14, 90–91 · 构建变量 159 |
| `source/scripts/policies/macos-27.3-26C5035r/App/verification.json` | 摘要或卷 4–5 |
| `source/scripts/policies/macos-27.3-26C5035r/OS/verification.json` | 摘要或卷 4–5 |
| `source/scripts/policies/macos-27.3-26C5035r/SystemOS/verification.json` | 摘要或卷 4–5 |
| `source/scripts/prepare-macos-install.py` | 别名 59, 62 |
| `source/scripts/software-aes-26C5035r.json` | 摘要或卷 2 |
| `source/scripts/usb-xdci-26C5035r.json` | 摘要或卷 2 |
| `source/scripts/usb-xhci-26C5035r.json` | 摘要或卷 2 |
| `source/userland/metal/driver/Compiler.mm` | 构建 87 |
| `source/userland/metal/driver/MetalSPI.h` | 构建 2 |
| `source/userland/metal/driver/Pipeline.mm` | 构建 453 · SDK 条件 453 |
| `source/userland/metal/driver/TransferCommon.inc` | 构建 120 · SDK 条件 120 |
| `source/userland/metal/tests/conformance/cases/Metal4.mm` | 构建 361 |
| `source/userland/osk/TouchKeyboard.m` | 构建 32 |
| `source/userland/osk/unixnu-osk.m` | 构建 50 |

## 根目录临时入口

| 相对项目根目录 | 类型与行号 |
|---|---|
| `run_tm120_build.sh` | 构建 6, 13 · 构建变量 13 |
| `run_tm120_build_lf.sh` | 构建 6, 13 · 构建变量 13 |

## 核心与已检出子模块

| 相对项目根目录 | 类型与行号 |
|---|---|
| `UniXNU/components.toml` | 构建 12, 31, 89, 110, 130, 150, 172, 193, 214, 235, 257, 279, 301, 323, 345, 523, 543, 639 · 核心 364 |
| `UniXNU/drivers/AdrenoMetal/tools/replay-renderbox-alpha.mm` | 构建 2 |
| `UniXNU/drivers/AppleKeyStoreState/NativeKeyStoreSecureToken.h` | 构建 388 |
| `UniXNU/drivers/ArmDTPlatform/ArmDTPlatform.cpp` | 构建 54 |
| `UniXNU/drivers/GopFramebuffer/NativeLegacyDisplay.cpp` | 构建 476, 2407 |
| `UniXNU/drivers/GopFramebuffer/NativeTimedPresent.h` | 构建 18, 114 |
| `UniXNU/drivers/NativeMetal/cpp/air-to-nir/src/air_to_nir.cpp` | 构建 7640, 7668 |
| `UniXNU/drivers/NativeMetal/cpp/air-to-nir/tests/test_air_to_ir3.cpp` | 构建 606 |
| `UniXNU/drivers/NativeMetal/cpp/air-to-nir/tools/precompile_corpus.py` | 构建 5 |
| `UniXNU/drivers/NativeMetal/cpp/air-to-nir/tools/run_air_tests.py` | 构建 148 |
| `UniXNU/drivers/NativeMetal/objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm` | 构建 3, 38706 |
| `UniXNU/drivers/NativeMetal/objc/NativeAdrenoMetalV2/RustPacBoundary.c` | 构建 2, 14 |
| `UniXNU/drivers/SoftwareAES/OriginalAESABI.h` | 构建 10 |
| `UniXNU/kits/XnuPrelink/fixtures/fileset-26C5035r-symbols.json` | 构建 10, 16, 22 · 摘要或卷 3 |
| `UniXNU/kits/XnuPrelink/test_fileset_emit.py` | 构建 224 · 摘要或卷 236 |
| `UniXNU/local-tools/record-build-provenance.py` | 构建 30 |
| `UniXNU/profiles/os/ipados-27.0.1-24A446/patches/xnu/series` | 构建 9 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu/series` | 构建 2 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/host-vm-stats-count-ratelimit.patch` | 构建 3 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-darwin26-kpi.patch` | 构建 1–2 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-dyld-16k-image-alignment.patch` | 构建 22 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-locationd-state-deadlock.patch` | 构建 1, 4, 32 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-perf-strip-dev-overhead.patch` | 构建 1 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/patches/xnu-12377/macos-shared-region-size.patch` | 构建 2, 11 |
| `UniXNU/profiles/os/macos-27.3-26C5035r/profile.toml` | 构建 2, 5, 23, 25–26 · 摘要或卷 40, 88–89, 224–229, 233 |
| `UniXNU/scripts/build-adreno-metal-plugin.py` | 构建 21 |
| `UniXNU/scripts/build-adreno740-accelerator.py` | 构建 38, 44, 56 · 构建变量 41–42, 45, 48 |
| `UniXNU/scripts/build-fileset-release-reference.py` | 构建变量 69, 84 |
| `UniXNU/scripts/build-native-metal-plugin.py` | 构建 56, 466, 472, 479, 532 |
| `UniXNU/scripts/build-sheng-source-drivers.py` | 构建变量 137 |
| `UniXNU/scripts/build-sheng-source-storage.py` | 构建变量 78, 80–81, 85, 87, 141, 194 |
| `UniXNU/scripts/build-xnu-4k-baseline.sh` | 构建变量 22, 25 |
| `UniXNU/scripts/data/ioaccelerator-base-abi-26C5035r.json` | 摘要或卷 2 |
| `UniXNU/scripts/sync-devices.py` | 构建 388, 424 |
| `UniXNU/scripts/unixnu/cli.py` | 别名 21 · 构建变量 33, 48 |
| `UniXNU/scripts/unixnu/config.py` | 构建变量 36–37 |
| `UniXNU/scripts/unixnu/ipsw.py` | 构建变量 187–188, 190 |
| `UniXNU/scripts/unixnu/kernel.py` | 构建变量 70, 87, 389 |
| `UniXNU/scripts/unixnu/profiles.py` | 构建 22 · 别名 21, 34 |
| `UniXNU/templates/package.sh` | 构建 152, 154 · 别名 13, 15, 152–153 |

## 设备文档与记录

| 相对项目根目录 | 类型与行号 |
|---|---|
| `source/README.md` | 构建 9, 44 |
| `source/docs/APPSTORE.md` | 构建 3, 21 |
| `source/docs/BUILD.md` | 构建 21, 162, 235, 250 · 别名 237 · 核心 195 · 构建变量 235 |
| `source/docs/SLEEP-CHARGING.md` | 构建 9 |
| `source/docs/WEATHER.md` | 构建 3, 39, 58 |
| `source/drivers/LiuqinGpu/README.md` | 构建 21 |
| `source/firmware/README.md` | 构建 41 |
| `source/reports/README.md` | 构建 7 |
| `source/reports/installer-runs.md` | 构建 91, 94, 193, 261 |
| `source/reports/onepluspad-gap.md` | 构建 14, 35, 114 |
| `source/reports/ram-starts.md` | 构建 316 · 核心 13, 45, 69, 99, 141, 172, 214, 244, 265, 288, 305, 323, 339, 353, 369, 384, 397, 411, 427, 439, 457, 474, 489 |
| `source/status/README.md` | 构建 10, 15 |
| `source/userland/metal/README.md` | 构建 57, 59 |

## 核心测试与参考文档

| 相对项目根目录 | 类型与行号 |
|---|---|
| `UniXNU/.github/workflows/macos.yml` | 构建变量 87 |
| `UniXNU/docs/building.md` | 构建 292 · 别名 32, 230, 329 · 构建变量 249 |
| `UniXNU/docs/drivers/adreno-metal.md` | 构建 4, 161 |
| `UniXNU/docs/drivers/ath12k-wifi.md` | 构建 76 |
| `UniXNU/docs/drivers/community-minimal-apple-acm.md` | 构建 18 |
| `UniXNU/docs/drivers/native-metal.md` | 构建 13 |
| `UniXNU/docs/drivers/qca-bluetooth.md` | 构建 9 |
| `UniXNU/docs/drivers/qcom-dwc3.md` | 构建 9 |
| `UniXNU/docs/drivers/qcom-iris.md` | 构建 9 |
| `UniXNU/docs/guide/boot.md` | 构建 160 · 别名 160 |
| `UniXNU/docs/guide/build-kernel.md` | 别名 26, 37 |
| `UniXNU/docs/guide/requirements.md` | 构建 107 · 构建变量 84–85, 109 |
| `UniXNU/docs/porting/arm64e.md` | 构建 42, 51, 101 · 别名 90 |
| `UniXNU/docs/porting/audio.md` | 构建 6, 59 |
| `UniXNU/docs/porting/bluetooth.md` | 别名 148–149 |
| `UniXNU/docs/porting/device-repository.md` | 构建变量 211 |
| `UniXNU/docs/porting/gpu.md` | 构建 16 |
| `UniXNU/docs/porting/macos.md` | 构建 3, 6, 14, 19, 55, 57, 60, 65, 68, 72, 75, 77, 93, 119–120, 129, 279–280 · 别名 118, 123–126, 138, 179, 181, 216–221, 227, 241 |
| `UniXNU/docs/porting/packaging.md` | 构建 85, 129 · 别名 20, 42 |
| `UniXNU/docs/porting/power.md` | 构建 258 |
| `UniXNU/docs/porting/steps.md` | 构建 48 · 别名 107, 151 |
| `UniXNU/docs/reference/cli.md` | 别名 105 · 构建变量 146, 148 |
| `UniXNU/docs/zh/building.md` | 别名 31, 220, 318 · 构建变量 239 |
| `UniXNU/docs/zh/drivers/adreno-metal.md` | 构建 135 |
| `UniXNU/docs/zh/drivers/ath12k-wifi.md` | 构建 68 |
| `UniXNU/docs/zh/drivers/community-minimal-apple-acm.md` | 构建 18 |
| `UniXNU/docs/zh/drivers/native-metal.md` | 构建 13 |
| `UniXNU/docs/zh/drivers/qca-bluetooth.md` | 构建 9 |
| `UniXNU/docs/zh/drivers/qcom-dwc3.md` | 构建 9 |
| `UniXNU/docs/zh/drivers/qcom-iris.md` | 构建 9 |
| `UniXNU/docs/zh/guide/boot.md` | 构建 149 · 别名 149 |
| `UniXNU/docs/zh/guide/build-kernel.md` | 别名 23, 34 |
| `UniXNU/docs/zh/guide/requirements.md` | 构建 107 · 构建变量 84–85, 109 |
| `UniXNU/docs/zh/porting/arm64e.md` | 构建 32, 40, 81 · 别名 71 |
| `UniXNU/docs/zh/porting/audio.md` | 构建 6 |
| `UniXNU/docs/zh/porting/bluetooth.md` | 别名 140–141 |
| `UniXNU/docs/zh/porting/device-repository.md` | 构建变量 217 |
| `UniXNU/docs/zh/porting/gpu.md` | 构建 16 |
| `UniXNU/docs/zh/porting/macos.md` | 构建 3, 6, 12, 17, 50, 52, 55, 60, 63, 67, 70, 72, 88, 112–113, 122, 262–263 · 别名 112, 116–119, 129, 168, 170, 203–208, 214, 228 |
| `UniXNU/docs/zh/porting/packaging.md` | 构建 71 · 别名 11, 30 |
| `UniXNU/docs/zh/porting/power.md` | 构建 282 |
| `UniXNU/docs/zh/porting/steps.md` | 构建 38 · 别名 84, 123 |
| `UniXNU/docs/zh/reference/cli.md` | 别名 99 · 构建变量 140, 142 |
| `UniXNU/drivers/NativeMetal/cpp/air-to-nir/README.md` | 构建 3, 56 |
| `UniXNU/tests/build/test_gpu_backend.py` | 构建 88 |
| `UniXNU/tests/build/test_hybrid_16k_and_ci.py` | 构建 143, 146 |
| `UniXNU/tests/build/test_root_policy_inputs.py` | 摘要或卷 22 |
| `UniXNU/tests/macos/test_airdrop_compat.py` | 构建 18 |
| `UniXNU/tests/macos/test_ids_compat.py` | 构建 19 |
| `UniXNU/tests/macos/test_macos27_fairplay.py` | 构建 2, 10 |
| `UniXNU/tests/macos/test_macos27_system_integration.py` | 构建 2, 11, 155, 195, 383 |
| `UniXNU/tests/macos/test_macos27_trackpad.py` | 构建 2, 10, 25 · 构建变量 24 |
| `UniXNU/tests/macos/test_materialize_library_apple.py` | 构建 2, 10 |
| `UniXNU/tests/macos/test_music_bridge.py` | 构建 1598, 1660, 1910 |

## 历史验证工具

| 相对项目根目录 | 类型与行号 |
|---|---|
| `verify-0.4.2-QObVD4/env.sh` | 构建 4, 10 · 构建变量 10 |
| `verify-0.4.2-QObVD4/init.sh` | 构建 24 · 别名 33 |
| `verify-0.4.2-QObVD4/probe/check.py` | 构建 6 |
| `verify-0.4.2-QObVD4/verify-products.py` | 构建 5, 49 |
| `verify-0.4.2-pre.1/repack.py` | 构建 7, 33 |
| `verify-0.4.2-pre.1/verify.py` | 构建 53 |
| `verify-update-NH94hB/drivers.py` | 构建 4 |

## 由目录绑定的签名策略

所有窗口均只在旧 profile 下存在。策略头和验证记录属于特定镜像，多个卷需要共享同一安装所有者信任锚。不得把 Beta 头拷到正式版目录。

- `source/scripts/policies/macos-27.3-26C5035r/App/manifest.header.bin`
- `source/scripts/policies/macos-27.3-26C5035r/App/trusted-key.bin`
- `source/scripts/policies/macos-27.3-26C5035r/App/verification.json`
- `source/scripts/policies/macos-27.3-26C5035r/OS/manifest.header.bin`
- `source/scripts/policies/macos-27.3-26C5035r/OS/trusted-key.bin`
- `source/scripts/policies/macos-27.3-26C5035r/OS/verification.json`
- `source/scripts/policies/macos-27.3-26C5035r/SystemOS/manifest.header.bin`
- `source/scripts/policies/macos-27.3-26C5035r/SystemOS/trusted-key.bin`
- `source/scripts/policies/macos-27.3-26C5035r/SystemOS/verification.json`

## 现有安装包清单

下列清单的 name、Apple URL、解压后内核摘要、三窗口成员及 image_bytes 已逐一读取。它们都指向旧系统。未对所有历史安装镜像重新解包。

| 清单 | 系统 | image_bytes |
|---|---|---:|
| `pack/0.4.1-tm120/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
| `pack/0.4.2-tm120/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
| `pack/0.4.3-loc/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
| `pack/0.4.3-tm120/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
| `verify-0.4.2-QObVD4/pack/0.4.2/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
| `verify-0.4.2-pre.1/pack/0.4.2-pre.1/pack.json` | macOS 27.3 (26C5035r) | 17,603,493,888 |
