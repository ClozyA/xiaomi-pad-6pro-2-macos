# 小米平板 6 Pro 迁移至 macOS 27.3.1 的可行性

**建议保留 733ec93，在独立目录并行增加 26C91。当前可进入主机适配阶段，尚无可供 liuqin 启动或升级的正式版镜像。** 旧版 26C5035r 继续作为默认值。最先要做的是打通双版本选择、七份设备 ABI 数据与三卷校验，随后才能评估可启动性。系统设置中的“软件更新”不适用。

适用设备为 liuqin，SM8475、Adreno 730、12 GB + 512 GB、天马屏。研究取证时间为 2027-01-01 UTC。本报告采用代码、只读获取的上游差异、Apple 归档分段校验和临时目录实验。没有向项目工作树应用补丁，没有生成可刷写安装包、启动设备、更改分区或发布。

[固定位置与行号](pins.md) · [222 个 XNU 补丁与 20 个设备补丁](patches.md) · [实施顺序、验收和回退](validation.md)

本文采用 [构建说明](../BUILD.md) 中的多仓库目录结构。`source/` 表示本仓库，`UniXNU/` 和 `uefi-sheng/` 是同级检出目录。索引中的 `pack/`、`verify-*/` 和 TM120 脚本属于本地研究环境，仅供对照。

## 一、判断依据

| 层次 | 本轮实际证据 | 仍待解决 |
|---|---|---|
| 核心与补丁 | 两版选择相同的 222 项，干净 XNU 副本顺序应用 222/222。两版 KC 均能解析旧启动依赖 | #475 三处无法原样应用。仍需真编译、预链接、检查镜像尺寸 |
| Apple 输入 | 新 IPSW 的产品、机型、三卷成员、KC 和 App 摘要已独立核验 | OS、SystemOS 全量解包与三卷 UUID、签名策略、块哈希表未验证 |
| 图形与外设 | 588 条可直接按名字匹配的绑定记录在新 KC 都存在，全部地址集合有变。八个类的虚表符号均移动 | 缺七份 liuqin 专用数据，16 个显示别名也须复核。没有 26C91 蓝牙服务适配证据 |
| 安装及更新 | 现有程序有保留原 Data 的更新路径，合成数据通过边界、身份和续传隔离检查 | 目标实际 image_bytes、现有分区余量、真实 Data 可读写和降级兼容性未知 |
| 实机 | 只有上游另一块开发板的自述及本地旧版历史 | 26C91 在本平板上启动、稳定性、权限改善均未验证 |

### 快照与来源

- 设备仓库以 `dev` 的 `ce70976f418d6afb118c828146b168c8b5f3fe69` 为最终核对基线。主机实验在独立副本完成，已复核研究期间新增的定位服务、Wi-Fi 打包和测试改动。
- 核心固定 `733ec93c4b6e41e9b08eef71c7062a9f4758418f`，固件固定 `f8cd5789f33614fabee0901fbb512b050efbaa58`。核对了 `source/scripts/build-mac.sh:22`、本地 HEAD、子模块和既有装配树的实际指向。设备与核心的 commit 都无法单独完整描述本地输入。
- [UniXNU #475](https://github.com/UniXNU/UniXNU/pull/475) · [逐文件变更](https://github.com/UniXNU/UniXNU/pull/475/files) 仍开放，GitHub API 报告 base `bd69c18a676cbd106c6b0ec2ca0903cbbac884a1`、head `3714d05b04a8b961f0267eda58ed5b1c8c44809d`。从 733ec93 到该 base 相差 50 次提交。查询时主线 `7058ae8ff655` 的目录树仍无 26C91。
- [XnuPrelink #17](https://github.com/UniXNU/XnuPrelink/pull/17) · [文件差异](https://github.com/UniXNU/XnuPrelink/pull/17/files) 仍开放，base 和查询时主线均为 `0ac4483f0ae82dda136c6fb831e43ddeb7924c30`，head `813d1f53d7f0a9b99b6050156412156a3a025995`。主线未包含此 JSON。
- #475 作者在 Radxa Dragon Q8B（SC8280XP、Adreno 690）上以 `ccd2dc1` 和相同 profile 值测试了全新安装与从 Beta 更新，报告桌面、NativeMetal、以太网、Wi-Fi、隔空投送和睡眠唤醒工作。另一次用这份变更构建了 203 个补丁的内核，没有启动该构建，也没有在 main 上构建。#17 的链接和启动证据同属 Q8B。该结果支持跨版本思路，不能证明 liuqin 的驱动、数据或桌面可用。

## 二、两个 PR 逐文件评估

表中“可应用”指在干净 733ec93 和包含本地修改的独立副本中通过文件级应用检查。#475 共 11 个文件，其中 8 个可直接应用。#17 单独检查。

| 文件 | 兼容性及建议 |
|---|---|
| `UniXNU/components.toml` | **需手工合并**。#475 给 ArmCpu、ArmDTPlatform、Adreno740、NativeMetal、GopFramebuffer、SoftwareAES、AppleKeyStoreState 七项增加 os_abi。干净基线在约 276 行遇到 AppleKeyStoreState 修订上下文差异，已有修改的树先在约 86 行遇到 0003。只合入核实过的元数据并保留实际依赖。不要把所有条目改成已验证。|
| `docs/porting/macos.md` | 可应用。上游说明面向通用设备。保留本机双 profile 和独立验证说明。|
| `docs/zh/porting/macos.md` | 可应用。若迁移成双版本，增加新键，保持旧键。|
| `profiles/os/macos-27.3.1-26C91/configs` | 可应用。相对符号链接指向 Beta 同名目录，已确认本地目标存在。|
| `profiles/os/macos-27.3.1-26C91/patches` | 可应用。同样为符号链接，实际使用 733ec93 的补丁目录。维持旧目录可读，修改共享文件会影响两版。|
| `profiles/os/macos-27.3.1-26C91/profile.toml` | 可应用。整套保留目标 IPSW、KC、早期初始化、卷标识和摘要。另行决定 SMB 依赖范围，详见下文。|
| `scripts/build-adreno740-accelerator.py` | 可应用。第 44、56 行让 26C91 走 IOAccelerator 与 272 个 IOService 槽位。`source/board.toml:36` 确实调用它，不能因实际 GPU 是 730 就跳过。|
| `scripts/data/ioaccelerator-base-abi-26C91.json` | 可应用。136 字节实例、272 个虚表条目，KC 摘要符合实测。它只覆盖加速器基类。要隔离 `build/gpu-analysis` 已缓存的审计结果。|
| `scripts/unixnu/profiles.py` | **需移植解析逻辑**。原基线缺少上游设备 profile 搜索上下文，约 37 行失败。仅移植完整版本优先和按板卡配置消歧的逻辑即可在临时副本通过 15 例。|
| `templates/package.sh` | 可应用，但模板不控制现有设备。上游模板旧分支仍把较宽的别名固定到 Beta，双版本入口须使用完整名。|
| `tests/build/test_optin_device_hooks.py` | **固定核心没有此文件**。移植相关解析测试到现有测试目录，另测运行时构建号、旧版默认值、输出路径和负例。|
| `UniXNU/kits/XnuPrelink/fixtures/fileset-26C91-symbols.json` | #17 唯一文件，可在当前子模块直接增加。只读对比发现 PR 描述写两项，实际 JSON 有三条 sites，依次涉及 `_unixnu_kernel_stack_shift`、`_ipc_kernel_map`、`_kernel_map`，后两项带 +4。按文件做测试。|

**固定依赖有两层。** `git ls-tree 733ec93 kits/XnuPrelink` 及实际检出都是 `c9082c97af3e5445dbce5e1739d24dfa225c0042`，核心 `components.toml:364` 的后备 revision 却是 `dde468a0`。`scripts/unixnu/components.py:98–124` 优先已解析模块和非空本地目录。当前装配树指向 `UniXNU/kits/XnuPrelink`。PR 基线中的 gitlink 已是 0ac4483f，#475 本身没有更新此指针。从 c9082c97 到 0ac4483f 仅新增一份 24A446 机型数据。本轮选择在临时 c9082c97 副本叠加 #17。后续可在子模块初始化之后按固定 SHA 回放该文件并记录内容摘要，或锁定含该文件的已审查子模块修订，同时对齐目录、后备 revision 和构建来源记录。仅修改 `source/unixnu.lock` 无法完成此事。

`fileset_match.py:330–334` 和 `fileset_emit.py:673–687` 已按 KC SHA-256 与 entry 查找数据，支持加数。实测旧、新各命中三项，错误摘要命中零项。这里使用合成的 native 符号表，尚未验证新编译内核真实解析。完整预链接是独立验收项。

**避免顺带升级主线。** `source/patches/unixnu/0003-…` 让共享 Adreno740 代码去除 Sm8550Platform 依赖。若改了同一段 os_abi，原补丁的正反向上下文都会受影响，因为 `build-mac.sh` 和 `package.sh` 会重复检查。建议把 0003 的依赖和该条元数据整理为一个可重复应用的变更。0004 在 #475 base 和查询时 main 上抽取的两个对应脚本中均不能正向应用，也不能反查已应用。733ec93 的 macOS series 比 #475 base 的同名 series 多列出 shared-region-size、memwired-booter-size-accounting、swapin-io-priority、host-vm-stats-count-ratelimit 四项，另有架构层调整。不要混用两代 series。

## 三、系统输入与实际校验

两份 profile 继续采用 `arm64e`、`macosx`、Darwin `25.5.0` 与 XNU `12377.121.6`，源码修订 `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`。DriverKit、TrustCache 头和六个参考源相同。profile 注释中的 Apple 原生内核版本从 13432.60.57 变为 13432.61.2，移植版仍从上述 12377 编译。因此验收应分别记录系统构建号和运行内核，不能要求 `uname -r` 等于 Darwin 26。设备仍用 Mac17,11、k114cap、芯片 0x6050、board 4 的 Apple 身份。物理设备仍为 SM8475。

用 #475 profile 指定的 Apple CDN 归档 `UniversalMac_27.3.1_26C91_Restore.ipsw` 做 HEAD 与校验范围的 HTTP 206 请求。归档长 25,731,481,818 字节。读取 ZIP 目录及 BuildManifest，确认 ProductVersion 27.3.1、ProductBuildVersion 26C91、支持 Mac17,11。198 条身份中，匹配的 Erase、Upgrade 与 macOS Customer 三条取到相同成员集。应按核心 `scripts/unixnu/ipsw.py:218–231` 的 Erase 身份筛选。未保存完整 IPSW 或分发镜像。

| 输入 | Beta 成员 | 26C91 实测成员 | 判断 |
|---|---|---|---|
| 内核缓存 KC | `kernelcache.release.mac17j` | `kernelcache.release.mac17j` | 名字相同，内容已变。归档 DEFLATE，解压与 LZFSE 还原后 124,583,936 字节 |
| OS | `141-22233-021.dmg.aea` | `141-78788-090.dmg.aea` | ZIP 存储，11,274,289,152 字节。解包输入的明文文件名应由 `disk_image('OS')` 返回 |
| SystemOS | `141-22145-021.dmg.aea` | `141-78703-092.dmg.aea` | ZIP 存储，2,415,919,104 字节 |
| App | `141-22106-021.dmg` | `141-78526-093.dmg` | ZIP DEFLATE，压缩后 33,372,814 字节，解压后 52,428,800 字节 |
| 设备树与信任缓存 | 旧归档成员 | `DeviceTree.k114cap.im4p` 及三个新成员名对应的 `.trustcache` | 成员存在，后续须从同一 BuildIdentity 获取并校验，不重用旧内容 |

三卷的压缩方式符合当前打包器的成员类型分支。仍需单独验证两份 AEA 的实际处理、解包后的大小和新版块表。归档大小或下载量都不能用作分区预算。

| 新版本输入 | SHA-256 | 卷 UUID（来自 PR，仍需独立核对） | 本轮校验 |
|---|---|---|---|
| KC | `0c825660283362c6cfaf03a042f4d3e819d1c83d75b9d8fef980db0965157b87` | 不适用 | Apple 成员经本地打包器还原后相符，亦与两 PR 相符 |
| OS | `efda5932e82e16be774cc93f6fb75072dfc8033f44f2c4a7bcfd0ebc90679f02` | `F0E48403-5DA1-4FCB-9A47-9ECA8B7D9D5A` | 只核对归档元数据 |
| SystemOS | `fb1c25bc24936addb7dbf524db6d57fb552abf5fdb4598d2631bbd28d5d2c4fc` | `5D539B86-239C-47DB-AF3B-814AC7D54482` | 只核对归档元数据 |
| App | `dce4486e4d8e380b32fff4500e10c60cd97ede2dccfa8a5e2b63f7a85d31a326` | `8954AB8F-1EC7-4520-B41C-D1739B3E5597` | Apple 成员的明文 SHA-256 相符 |

核对 `early_security_init` 已随新 KC 改变，未做独立执行验证。`boot-uuid`、`apfs-preboot-uuid`、`payload.adt.root_match_volume_uuid` 与 OS 卷标识必须一致。`CONFIG_XNU_OWNER_DATA_VOLUME_UUID` 属于独立 Data 卷，不能换成 OS 卷标识。

### 预链接范围的选择

上游 #475 base 的旧 profile 比 733ec93 旧 profile 仅在 `kernel.prelink.roots` 上多三项。两份真实 KC 各有 370 个文件集条目。用固定 XnuPrelink 的 `dependency_closure` 分别对两版运行，旧 74 个根都解析成 88 个依赖项，#475 的 77 个根都解析成 91 个，差集仅 `com.apple.kec.Compression`、`com.apple.kext.triggers`、`com.apple.filesystems.smbfs`。这三个来自上游既有 SMB 功能，不是 26C91 新引入的启动依赖。首轮建议保留 #475 原始 profile 方便审计，设备级首个对照构建仅选择旧 74 根，另测完整 77 根和体积差异。真实链接与运行证据决定最终选择。
## 四、liuqin 驱动兼容性

### 七份缺失的设备 ABI 数据

现有七个 JSON 都绑定 `d1003b51…` 的旧 KC。两个 PR 均未提供它们的 26C91 版本。下表所有短文件名位于 `source/scripts/`，新文件应与旧文件并列。静态比对只读两版 KC 的符号表和预链接依赖，逐文件统计 `bindings` 或 `functions` 的键在各自启动依赖中是否可以直接同名匹配，并比较这些名称对应的地址集合。**按文件累加 604 条，其中 588 条在两版直接同名匹配，这 588 条的地址集合全部变化。** 统计不表示 588 个独立函数，也不证明调用签名或语义一致。

| 原文件 | 调用点与实测结果 | 26C91 需要重验的内容 |
|---|---|---|
| `legacy-display-26C5035r.json` | `build-liuqin-gop-display-27.py:35`。直接同名 4/20。另 16 个 `_native_legacy_*` 是本地别名 | IOMobileFramebufferLegacy 旧表 483 槽、实例尺寸、纯虚目标、方法与回调、表面元数据、旋转、帧提交和唤醒。别名须逐一确认，不可当缺失 Apple 符号 |
| `hid-device-26C5035r.json` | 同脚本 492。直接同名 4/4 | IOHIDDevice 旧表 334 槽、派生类、触摸报告和键盘事件 |
| `usb-xdci-26C5035r.json` | 同脚本 676。直接同名 4/4 | AppleUSBXDCI 旧表 384 槽，设备角色、枚举和日志链路 |
| `usb-xhci-26C5035r.json` | 同脚本 677、718。直接同名 4/4 | AppleUSBXHCI 旧表 427 槽，主机角色、供电与扩展坞 |
| `software-aes-26C5035r.json` | 同脚本 830–837。直接同名 69/69 | IOAESAccelerator 旧表 285 槽、实例 0x120 与 `drivers/SoftwareAES/OriginalAESABI.h`。确认服务及时就绪，缺数据时应在构建前拒绝 |
| `net-ether-26C5035r.json` | 同脚本 895。直接同名 493/493 | IOEthernetController 及接口旧表 400 / 346 槽，IOKit 网络头、导入、en0 注册 |
| `iosurface-26C5035r.json` | `build-liuqin-adreno-kits.py:238`。直接同名 10/10 | IOSurface 的十个函数接口、LiuqinGpu 共享表面、生命周期、同步、锁顺序及实际渲染 |

七个相关类（网络含两个类，IOSurface 此处按函数）与 IOAccelerator 共八个虚表符号均移动。按符号表观察，到下一符号的跨度在两版相同，这只是重建时的初筛证据，不能推断每一个槽位或方法签名都相同。旧表长度只用于对照。新表须在目标 KC 上独立生成和复核，明确绑定其完整 SHA-256，并在构建前一次性比对所有表，避免仅做表间相等检查或直接把旧 JSON 改名。

### 设备与用户态文件

| 文件或目录（相对 source） | 判断与验收 |
|---|---|
| `scripts/build-liuqin-gop-display-27.py:25–38,100,489–599,620–624,676–896` | 现有条件只接受配对的 24A446/iPadOS 或 26C5035r/macOS。新增明确的 26C91/macOS 组合，未知组合拒绝。旧表中的固定槽位、方法、纯虚目标和绑定必须和新表同步验证。保留旧版分支。 |
| `drivers/LiuqinAdreno/`、`drivers/LiuqinGpu/`、`scripts/build-liuqin-adreno-kits.py`、`scripts/fetch-liuqin-adreno-firmware.py` | 保留 Adreno 730 固件与 SM8475 映射、4 KiB GPU 页和设备共享空间实现。既要测核心的 IOAccelerator，也要测本机 IOSurface 与 `drivers/LiuqinGpu/tests/IOSurfaceModel.h`。验证提交、回收、休眠恢复及压力时无 GPU 超时。 |
| `userland/metal/driver/{MetalSPI.h,Compiler.mm,Pipeline.mm,TransferCommon.inc}`、`scripts/build-turnip-metal.py` | 保留 `gpu_backend="m2v"` 作为后备。`build-mac.sh:190–192` 在检测到 TurnipMetal.bundle 时自动加 `gpu-turnip=1`，须显式确认实际加载。27.3 SDK 条件、macOS 26 部署目标和 27.3.1 的个别测试注释均不能证明新 OS 已通过。检查私有 Metal 接口、编译器和纹理用例。 |
| `patches/gopframebuffer/*`、`package/ShengExternalDisplay.cpp`、`package/BootWatchdogPolicy.c` | 固定 1800×2880、横屏旋转、`dpu-scanout=0`、`fb-gpu=1`、`vsync=60`、`vsync-fixed=1`、`dp=0`。保留外屏缓冲区预留。根目录带 tm120 字样的旧脚本不是本轮默认设置。 |
| `drivers/ShengHidInput/`、`drivers/ShengNovatekTouch/`、`firmware/novatek/`、`firmware/StartStage/` | 首轮只验 12 GB 天马屏 `touch-fw=1`，核对选择页、安装 DTB 与 macOS 参数一致，测试边缘触控、方向、键盘保护套和唤醒。华星屏与 8 GB 独立回归。 |
| `drivers/QcomDwc3/`、`drivers/QcomXnuUsbDebug/`、`patches/armdtplatform/*` | 保留 SM8475 寄存器配置、USB 主机供电修正和 `usb=1`，确认设备/主机角色、存储、唤醒和调试输出。不要借用 SM8550 常量。 |
| `drivers/ShengUfs/RootLayout.h`、`drivers/ShengUfs/`、`package/SoftwareAesProbe.cpp` | 保留 UFS 设备配置与根布局协议。重建三窗口与 hash 对象，验证 RamBlock 持久化、只读根、异常块拒绝及 Data 绑定。更换 Apple 系统不要求同步更换安装器 Linux 内核或 `installer/apfs.ko`。 |
| `scripts/build-qca-bluetooth.py:20–23`、`drivers/QcaBluetooth/src/` | 内核端使用 macOS TTY 和 QCA6490 / WCN6855 路径，可保留后回归。必须与用户态版本问题分开处理。 |
| `scripts/build-bluetooth-userspace.py:21–46`、`drivers/QcaBluetooth/tools/{build-userland.py,build-type0.py,native_macos27.py}` | **完整功能阻断项**。两个构建工具目前只按 macos27 选择同一套布局。`native_macos27.py:112–115` 严格核对 bluetoothd 的 arm64e 切片 SHA、UUID 与子类型。需取得经核对的 26C91 兼容实现，用 build 选择，经签名、启动、发现、配对、耳机、睡眠重连验证。没有实测目标切片，不宣称已经观察到具体报错。未知布局应拒绝，禁止放宽身份检查。 |
| `drivers/LiuqinWifi/`、`drivers/IONetworkingFamily/`、`package/{WifiNet.cpp,WifiScan.h,WifiScanResult.h,WifiLink.h,WifiAwdlCore.h,LiuqinEthernet.cpp}` | 重新验证 26C5035r 时观察到的 Apple80211 扫描结果、PHY 模式、IOCTL、AWDL 与网络接口格式。依次检查有线、Wi-Fi、DHCP、断连恢复、休眠唤醒和隔空投送。 |
| `scripts/build-wifi-userspace.py:91–118`、`scripts/liuqin_location.py`、`userland/location/` | 最近合入的用户态定位回退与 Wi-Fi、TurnipMetal、MiPadTools 共享附加包。检查新系统服务注册、授权和实际文件清单。旧定位故障不预设会被系统升级修复。 |
| `patches/applekeystorestate/0001-securetoken.patch`、`package/LiuqinStatus.*`、`package/BootReset.c`、`package/NextStart.h` | 保留本地账户、钥匙串、锁屏与更新请求路径。该补丁有一处 26C91 注释，不能作为登录或升级兼容证据。复核新旧账户解锁和重启请求。 |
| `package/ThermalLevel.h`、`package/ShengBattery.cpp`、`package/LiuqinSleep*`、`hal/`、`userland/osk/` | 验证 thermalmonitord 与 powerd 接口、温度分级、充电与休眠、CoreAudio 路由和系统键盘辅助功能。旧版进程行为与地址说明需重新取证。 |
| `soc/sm8475/`、`feeds.toml`、`dts/`、`firmware/`、`configs/liuqin_macos*_defconfig` | 保留本地 SM8475、12 GB 内存表、16 KiB CPU 默认、4 KiB CPU 备用、`LIUQIN_VENDOR_HW=0`、原固件和保留内存。4 KiB 后备单独验收。不要根据 lock 里的 Sm8550Platform 名称切换 SoC。 |

`components.toml` 内 #475 未新增 26C91 声明的已选 Beta 条目有 AdrenoMetal、ShengUfs、ShengHidInput、ShengNovatekTouch、QcomGeniSpi、RamBlock、QcaBluetooth、QcomDwc3。DarwinBoot、XnuPrelink、AirNir 和 VerifiedRoot 的 os_abi 本来为空。733ec93 的解析器未把这个字段当作本机启动资格检查。生成树中 QcaBluetooth、ShengUfs、ShengHidInput、SoftwareAES 确实来自设备仓库，Adreno740 和 XnuPrelink 则来自核心。`UniXNU/scripts/build-native-metal-plugin.py:56,472` 仍锁旧 profile 和 expected_build，属非默认路径。不要为迁移本机而切换至 NativeMetal。

## 五、系统版本从哪里进入安装器

以下按实际数据流列出需要改动或防止复用的位置，行号详见[索引](pins.md)。文件均相对项目根目录。旧系统目录和历史证据应保留。

| 入口 | 当前行为 | 落地改法 |
|---|---|---|
| `source/board.toml:9,94,166–201,339` | 默认 profile、标题、14 条 text_fixups、runtime.build 和单一 defconfig 键。当前没有按 OS 分离的 overrides | 保留 Beta 默认值。给新版增加 `package.defconfig` 键及 `os_overrides."macos-27.3.1-26C91".payload` 和其 runtime 子表，设置标题、构建号并显式隔离整个数组。原始 board 直接读取者也必须先做选版合并。 |
| `source/scripts/build-mac.sh:22–31,110–142,151–154,187–201,225–258` | 核心、UEFI、IPSW URL、WORK、KC、多个 macos-27、pack/boot 的 macos 别名、两处旧 OS 文件名、固定产物目录。sources 会更新子模块，package 会整理生成树 | 建立一个解析入口，显式传完整 profile。用实际 `Context.work` 和 `Ipsw.disk_image('OS')`，不拼成员名。账户、seed、blank、base、pack、first-start、状态应用和编译目录全部隔离。 |
| `source/scripts/package.sh:13–14,89–99,153–170,225,243–286` | 白名单只接旧版，还会把完整名缩成 macos-27，外部 KC 环境变量优先，重复检查补丁 | 接受两版完整名并贯穿 prepare、release 和工作目录。拒绝冲突的外部变量。保留 8 GB 和备用 4 KiB 分支的独立输出。 |
| `source/scripts/prepare-macos-install.py:59,62,67–117` | 两次使用宽别名，默认种子 UUID 来自主 defconfig。检查生成文件已存在后可提前返回 | 共用完整选择器，绑定正确 defconfig、Data 来源及三窗口。检查缓存内容和版本，在新的空构建树生成三份匹配策略。 |
| `source/scripts/build-userdata-macos.py:50,52,55–60` | 三次使用宽别名，读取工作树内三个 hashes.bin | 三个入口统一 profile，验证每个 `*.vroot` 及其窗口，不能仅检查文件存在。 |
| `source/scripts/check-liuqin.py:136–146` | 写死旧策略路径，头长度、记录和非空 fixups 数量检查均不足以证明选版正确 | 读取已解析目标，匹配 profile 的 SHA、UUID、策略和预期修正清单。未审查新版数据时阻止正式产物。 |
| `source/scripts/policies/macos-27.3-26C5035r/{OS,SystemOS,App}/` | 每个包含策略头、信任锚和验证记录。旧三组对旧版通过，换新 profile 均拒绝 | 以目标实际镜像重建并验证。核心支持本地完整策略源，若要支持仓库头部预检，也要按新 profile 建独立目录。密钥及完整块表留在本机。 |
| `UniXNU/scripts/unixnu/{config,profiles,ipsw,kernel,runtime,root_policies}.py`、`scripts/build-sheng-source-storage.py:78–87` | 目录、IPSW build、解压 KC、runtime、三卷策略分别取值。环境变量可覆盖输入。策略可从本地或仓库获取 | 使用同一解析结果贯穿所有阶段。保留 KC 摘要与策略签名校验，核实输入来源、卷摘要及三卷共用所有者。 |
| `source/scripts/make-installer-pack.py:101–114,140–160,187–248` | 遍历全部身份，按缓存文件存在挑三卷，219 是找不到时的错误，236 是 KC 成员校验，245 才写死旧系统显示名。会清理目标目录 | 定位匹配的唯一 Erase 身份，检查构建号、成员和摘要，不接受多组命中。由同一 profile 生成 name 和明确的 os_build，重算成员偏移、窗口、表、KC、payload 差分和 manifest。跨内存变体添加时先核同版。 |
| `source/installer/tablet/{bootimage.py,setup.py,system.py,apple.py}` | `setup.py:580` 是就绪检查，623–624 从 pack URL 下载。`bootimage.py:29–89,181` 读取 pack 并验证 KC 和 payload，系统名进启动记录。设备端没有同等的 26C5035r 下载常量 | 增加版本、机型和跨版本更新资格检查，旧包若缺目标字段要兼容识别或明确拒绝。安装器产品版本与 macOS 版本独立。 |
| `source/.github/workflows/build-tm512-installer.yml:182–297,347` | Beta seed 缓存、上游 0.1.7 和 0.1.8-clozya 旧镜像来源、摘要、blank.dbr、WORK、KC 及报告路径 | 首轮禁用旧种子复用。后续按 profile、镜像摘要、种子格式和输入摘要区分，复查 `scripts/installer_ci.py` 的 pack-source 记录。仅审阅，未触发工作流。 |
| `source/.github/workflows/macos-lab.yml:1,9,43–44,74,112,179`、`porting-record.yml:23` | lab 固定核心、固件、IPSW build、目录及 macos 别名。后者只固定检查器修订 | 核心保持不变，未来实验流程显式选版。不要把检查器修订当作系统版本。 |
| `run_tm120_build.sh`、`run_tm120_build_lf.sh` | 第 6、13 行写死 WORK 和 KC，另有旧 seed 复用和删除输出目录行为 | 不使用它们构建正式版。旧 verify 目录是证据。六份现有 pack 清单均指向 Beta，目录见索引。 |
| `source/porting.toml:6–7`、`README.md`、`docs/BUILD.md`、`docs/INSTALL.md`、`reports/` | 新旧材料混有早期 12+256 华星机型叙述。旧报告、样例和测试固定历史系统 | 实施时分开记录 TM512 与其他机型证据，保留历史。声明 26C91 已支持必须有对应验证。 |

**特别注意文本修正。** 14 条中有 dyld 缓存 .03 两条、.11 一条，appstoreagent 一条，loginwindow 两条，MenuBarAgent 八条。733ec93 以覆盖替换列表，省略新表的字段会继承全部旧项。先隔离，逐项记录目标构建、功能必要性与验证依据，未确认的项目保持禁用并显式标注功能差距。登录窗口涉及休眠后锁屏，必须独立测试密码保护。视觉效果的八条不作为首轮启动的前置条件。不能通过减少计数、关闭完整性检查来宣称通过。

进入实现前先读[验证清单](validation.md)，尤其是全新构建时的准备顺序、旧数据保护和实际回退限制。
