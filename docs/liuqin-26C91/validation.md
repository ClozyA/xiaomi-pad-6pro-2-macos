# 26C91 实施顺序与验收清单

[主报告](README.md) · [版本索引](pins.md) · [补丁核对](patches.md)

**本轮结论是可以开始独立主机适配。当前不具备升级现有平板的证据。** 以下先列已完成的实验，再列尚待执行的工作。空框都代表未来任务。设备操作和发布不包含在研究授权内。

## 1. 已完成的只读研究及临时实验

| 实验 | 真实结果 | 边界 |
|---|---|---|
| 读取两个 GitHub PR 的 API、diff、patch、主线和基线树 | 两 PR 均 open，均为单提交。#475 变更 11 个文件，#17 仅 1 个 JSON | 以取证时快照为准，后续需复查 head |
| `git apply --check`，干净核心与带本地修改的副本 | #475 两者均失败，差异涉及 components、profiles 和缺失测试文件，排除这三项后其余 8 个在两副本均可应用。#17 在 c9082c97 直接通过 | 原工作区只做检查。实际应用均在临时副本 |
| 当前本地核心补丁与子模块补丁 | `git apply --reverse --check` 20/20，含 10 个 unixnu、5 个 GOP、2 个 AdrenoMetal、3 个其他子模块补丁 | 不证明新组成的整套补丁可重复应用 |
| 新增第二个 profile 后使用原 733ec93 的 Context | `macos-27` 和 `macos-27.3` 都报多匹配。完整新名与 `macos-27.3.1` 读取新 IPSW，却继承 Beta runtime.build 和 14 条 text_fixups | 可重复的混版风险 |
| 临时摘取 #475 消歧逻辑，针对仅旧、仅新、双配置分别测五种输入 | 15/15 符合预期。双配置下宽别名报错，显式版本、完整名分别落到预期目录。另测两个完整名的板级覆盖，runtime 与 IPSW 构建号相符，新数组不继承旧值 | 测试里用空数组验证合并语义，未将空表认作合格产物 |
| `unixnu.patches.plan` 和逐个 `git apply` | 两版路径与顺序完全相同。架构 95 + SM8475 3 + OS 76 + liuqin 48 = 222。干净 XNU 副本 222/222 通过 | 未编译内核。未在另一套上游系列上重放 |
| 读取 Apple BuildManifest、解压 KC 与 App、对比 SHA-256 | 实际机型、构建号、归档成员、两项摘要均符合预期 | 尚未验证 OS 与 SystemOS 明文、APFS UUID、设备树和信任缓存实际内容 |
| 两版 KC 的 `dependency_closure`、符号和虚表元数据 | 74 根 → 88 项、77 根 → 91 项，两版均成功。七份设备文件 588 条可同名匹配记录的地址集合有变 | 不能推出类布局、签名、ABI 或预链接通过 |
| `python3.13 -B -m unittest discover`，XnuPrelink 加入 #17 后 | 74 项通过。另用合成 native 名称检查两份 fixture 各命中 3 条、错误摘要零命中 | 无真实新内核链接结果 |
| `unixnu.root_policies.validate` 的仓库记录检查 | 原三卷策略对旧版 3/3 通过，对新版 3/3 拒绝 | 仅检测预置记录与 profile 的一致性，未为正式版生成签名策略 |
| 设备主机脚本 | 下表 16 个脚本最终都返回 0，移植记录检查 13 个区域通过 | 当前设备代码的回归，不能计作 26C91 运行验证 |
| 临时稀疏文件调用真实 `System` 类 | 旧清单不匹配新包、旧进度不被新系统接管、正确 Data identity 可识别、错误 identity 被拒，系统恰好贴近保护区边界时可通过，增加 4096 字节被拒 | 使用合成 seed 大小和分区，未读写真机与个人数据 |

### 主机测试范围和复跑方式

使用项目的 `tools/env/bin/python3.13`（3.13.18）和独立设备副本。下列每项为 `source/scripts/check-<名称>.py`。

| 分组 | 通过项目 |
|---|---|
| 配置与打包 | `build-args`、`tm512`、`xnu-series`（48 XNU、5 GOP）、`pack-range`（4 项）、`installer-ci`（3 项）、`installer-verify`、`installer-recovery`（53 项） |
| 驱动与用户态 | `status`（283 项）、`refresh`、`gpu-hfi`、`copy-wait`、`wifi-scan`、`usb-host`、`touch-doze`、`sched-topology`、`location-fallback` |

首次运行 `installer-verify` 缺少 `zstd`，`installer-ci` 因临时文件副本无 Git HEAD 失败。把项目工具链加入 PATH，给临时副本提供独立 Git 检出元数据后，分别通过。`installer-ci` 的远端场景使用测试替身。同步增量后复跑 tm512、status、refresh、location-fallback 及移植记录。macOS 不直接运行仅支持 Linux/Windows 的 `run-host-checks.py`。本轮未重新运行 QEMU 全流程，交接文件中既有模拟结果仅作为旧版历史依据。

以下命令供后续在独立、具有 Git 元数据的实验项目根目录复核。工具链须已准备，设备与核心为同级目录。

```bash
set -e
export PATH="$PWD/tools/env/bin:$PWD/tools/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
PY="$PWD/tools/env/bin/python3.13"
(cd UniXNU/kits/XnuPrelink && "$PY" -B -m unittest discover)
(
  cd source
  for check in build-args tm512 xnu-series pack-range installer-ci installer-verify \
    installer-recovery status refresh gpu-hfi copy-wait wifi-scan usb-host \
    touch-doze sched-topology location-fallback
  do
    "$PY" -B "scripts/check-$check.py"
  done
  "$PY" -B ../UniXNU/scripts/porting-record.py check --device .
)
```

### 复核差异时的输入指纹

本次对 GitHub 返回的原始 diff 字节计算 SHA-256。若远端 head 或内容变化，先重新审阅差异。

| 文件 | SHA-256 |
|---|---|
| UniXNU #475 .diff | `f1f26bca544c777b348b1401a3f553f3ec66a044e50041aaadffa5f297a798b1` |
| XnuPrelink #17 .diff | `27c4bfe35dec8a45ad57bdb10b502dc4d6af96a2b85bdc37247d89a88c074d2e` |

### 复核差异时的输入指纹

本次对 GitHub 返回的原始 diff 字节计算 SHA-256。若远端 head 或内容变化，先重新审阅差异。

| 文件 | SHA-256 |
|---|---|
| UniXNU #475 .diff | `f1f26bca544c777b348b1401a3f553f3ec66a044e50041aaadffa5f297a798b1` |
| XnuPrelink #17 .diff | `27c4bfe35dec8a45ad57bdb10b502dc4d6af96a2b85bdc37247d89a88c074d2e` |

## 2. 实施阶段与停止条件

### A. 建立可重复的双版本实验树

- [ ] 独立项目根目录，单独检出 source、733ec93、f8cd578、所有实际子模块与本机应用依赖。记录 HEAD、变更摘要、未跟踪输入、工具链版本、PR SHA 和工作区状态。不在当前目录运行 sources、package、pack 或 TM120 外层脚本。回退基线应包含可复原的本地修改。
- [ ] 使用当前补丁顺序。为 #475 单独整理兼容 733ec93 的变更，把 #17 纳入子模块初始化后的确定性步骤，不靠手工修改 out/tree。全新检出和重复执行均须通过。特别验证 0003 的正反向检查和 0004 原有测试。
- [ ] 首个可交付子任务为**只做选版与预检**。旧版继续默认，新版必须显式给完整 profile。旧命令 `--os macos` 由设备包装器解析到默认完整名。双配置时对直接传给核心的 `macos-27` 拒绝歧义。未配置的完整名也应被设备入口拒绝，防止只有核心认识目标。
- [ ] 在一个入口解析出 profile、ipsw.version/build/url、device_class、实际 OS 路径、KC 路径及摘要、defconfig、WORK、runtime.build。明确传给 defconfig、fetch、status、IPSW、prepare、userdata、release、打包和复核。不允许继承意外的 `UNIXNU_*` 覆盖。路径和内容不符即停止。
- [ ] 用双版分别测试默认 16 KiB 及可选 4 KiB 的目录和配置，不混用 state.json。在 12 GB、8 GB 变体复测覆盖表，首个目标包仅收 12 GB。分离 `UniXNU/out`、`pack/{seed,blank.dbr,base}`、`seed-backup`、`first-start`、`turnip-metal`、`status-app` 和安装器输出。绝不读取个人种子作为通用模板。
- [ ] 对照原版重做一次不触碰现有输出的准备与配置测试。正式版在缺七份 ABI、策略或未知蓝牙布局时，应精确列出缺件并停止。通过条件为无串版，错误输入必拒绝。

### B. 按新版本准备系统和签名输入

- [ ] 先核实空间和 Xcode。旧文档的约 120 GB 是单项目参考，需另计并行副本与临时镜像。用已校验的目标 profile 读取 Apple 原始输入，核对产品、build、机型、Erase 身份、每个成员压缩方式和路径，确保只有一套匹配。
- [ ] 核实 OS、SystemOS、App 三卷实际摘要和 APFS UUID、KC 摘要、设备树和三份信任缓存，确认板级身份一致。使用项目既有的合规镜像处理与签名流程，拒绝摘要不相符、缺卷、缺信任锚和跨版输入。
- [ ] 先为干净实验树准备专用、非个人化的 Data 种子与策略输入。在 defconfig、fetch、status 和镜像下载后，运行**已经完成选版改造**的 `prepare-macos-install.py` 准备每卷完整块表、manifest、验证记录与策略头。使用本机所有者流程，三卷共享同一信任锚。核查全部块与签名，任何一个失败都不可打包。
- [ ] **注意顺序差异。** 当前 `build-mac.sh system` 只调用 `build-userdata-macos.py` 并转稀疏镜像，后者直接需要三个 hashes.bin。`package.sh:243–245` 自动 prepare 对先跑 system 的新目录可能太晚。`kernel.py:240–241` 也会预检根策略。没有目标预置头时应提前准备。当前 TM512 工作流 297 行已有显式 prepare 的例子，但所用 seed 属于 Beta。不要照搬其截短临时镜像的空间优化。
- [ ] 之后按 Format 2 完成 kernel、package、firmware，必要时复核 prepare，再生成 userdata、payload、bootimg。若先独立生成 userdata 做包准备，最终也必须核实它与本次 kernel、payload 使用完全相同的策略和对象。不可把同名旧文件视为准备成功。

### C. 驱动、运行时和真实预链接

- [ ] 完成主报告的七个独立设备文件、IOAccelerator 基类与 #17 sites，验证 build、KC SHA、类方法、实例大小、槽位、调用接口和本地别名。报告产物须包括真实对象、库和输入摘要。用混入一个 Beta 文件的负例检验拒绝逻辑。
- [ ] 先用 74 根减少差异，随后比较 77 根。完整编译、原始 KC 与真实 native 符号表预链接，保留日志和诊断摘要。不得跳过预链接、缺失项检查或签名验证。对照启动闭包、未解析引用、关键服务和 boot 体积。
- [ ] 蓝牙完整适配独立验收。若要先做没有蓝牙的主机研究构建，需要显式分离蓝牙用户态工具、依赖文件、运行时清单和服务声明，清楚记录功能缺失。无论是否能构建，该变体不计全功能通过。
- [ ] 逐项确认文本修正必要性。未核准的旧地址不得进入新 payload。登录、唤醒锁屏必须符合预期。检查用户态 Wi-Fi、定位、MiPadTools、音频、输入法、Metal 组件及信任清单来自同次构建。
- [ ] 准备好 UEFI overlay 与 DTB 后运行 `check-liuqin.py`，检查 12 GB 内存图、预留区、SM8475、天马触摸、CPU/GPU 页大小与本机组件来源。补跑 GPU、显示、电源、USB、网络、音频、账户和调度专项检查。
- [ ] 外层 boot v4 镜像 ≤ 201,326,592 字节，ramdisk ≤ 199,229,440 字节，payload 的内部 FAT 容量 256 MiB。三者口径不同。按项目约束检查内核参数 ≤ 1000 字节及本机配置，确认 TurnipMetal 确实装入。

### D. 打包与更新验证

- [ ] 在新目录按同一版本生成全新通用 Data 模板、尺寸表、基包、KC 差分、三窗口下载信息、表摘要、manifest 和最终 payload 摘要。测试从 Apple 成员重建 payload，与原构建逐字节核对。禁止把版本号、URL 或显示名改对就沿用 Beta 差分。
- [ ] `source/scripts/build-installer.py` 的 compiled 记录涉及启动选择页及更新请求头。保留目前 update 与 update-pre 行为。首次完整构建重建选择页与 Linux 环境，避免复用旧 `--linux-of`。安装器产品版本独立，MiPadTools 的“接收测试版”只控制项目发布渠道，不能选择 macOS build。
- [ ] 给 pack、安装器清单和安装前校验增加 os_build、允许迁移的来源与布局标识，兼容旧清单读取。不能仅凭安装器版本号更大自动把 Beta 用户带到 26C91。`installer_ci.py` 使用 HEAD 构建输入摘要，另锁定核心、子模块、本地补丁和 profile 内容。关闭未经跨版本验证的自动迁移及降级入口。
- [ ] 使用全新本地测试目录运行 `verify-installer-image.py installer.img --json installer.json --version "$VERSION"`、`shasum -a 256 -c installer.img.sha256`，再按主报告单独核验 OS 身份、URL、KC、三卷、所有清单和 seed。现有验包脚本核对 TM512 参数和产品版本，不能替代目标系统一致性检查。
- [ ] 完整主机模拟应包含 `check-installer.py`、`check-start-stage.py`、`check-update-flow.py`、`check-installer-vm.py`。覆盖干净安装、同版更新、旧→新、错误来源、未知构建、错误内存、面板不匹配、更新被取消、下载中断、块损坏、写启动前后断电、状态恢复和模拟恢复安卓。强制同版续传和精确标签，使用合成数据，不使用平板分区。

## 3. 为什么不能直接承诺无损更新

`installer/tablet/setup.py:704–711,896–925` 从当前引导中取回原 Data seed 和设备编号，以 seed 页数、identity 及原 store 判断是否匹配。更新路径使用原 seed，安装路径才创建新 store。`system.py:52–84,276–316` 从分区末端计算持久区位置。仅在布局可容纳、身份和头部均有效、系统也能使用旧数据格式时，才可能原位更新。

对 4096 字节对齐的输入，令 P 为 macOS 分区块数，D 为原 seed 对应的数据块数，I 为目标 image_bytes 除以 4096。必须满足

```text
bitmap       = ceil(D / 32768)
store_start  = P - 262144 - (1 + bitmap + D)
store_start >= I + 1024
```

这里保留 1 GiB 日志区和 4 MiB 间隔。旧六份 pack 均为 17,603,493,888 字节，此数不代表新版。设备标称 512 GB、board.toml 的整盘 LBA 以及从 Mac 安装的 200 GiB 默认值不能代替设备实际 macOS 分区和现有 store 测量。

- [ ] 使用已获批准的只读数据或离线备份验证分区大小、原引导、原种子和存储身份、头部 CRC、owner Data UUID、剩余空间与新镜像布局。任何不一致都拒绝更新，严禁自动改为全新安装。
- [ ] `system.py` 将恢复记录绑定到 manifest 摘要。旧状态不能冒充新版进度。将旧版未完成的安装或更新视为需要先恢复处理的状态。覆盖系统窗口前会清掉原可启动清单，`setup.py:776–825` 在核验后提交清单及新引导，存在中断窗口。它不提供保留完整旧系统的事务回退。
- [ ] 上机之前准备已验证可恢复的旧引导、整套旧系统窗口与表、原 Data 和匹配的种子、设备标识及分区布局备份。只恢复 boot 不会还原已经覆盖的系统窗口。升级后的 Data 也可能无法被旧系统识别，回退要有升级前完整备份和离线恢复演练。
- [ ] 优先在独立测试设备或独立、已验证的目标系统环境上完成首次启动。不要把新内核直接配旧系统卷。唯一可用平板若没有可恢复的完整旧环境，就留在主机验证阶段。

## 4. 未来实机验收，须另行批准

每次真实启动均须机主明确同意。首次只允许经批准的非破坏性 `fastboot boot`，进入测试环境后不自动写入。写分区、切槽、清空数据分别单独批准。RAM 启动本身不会在设备上提供缺失的 26C91 系统卷。记录到 `source/reports/ram-starts.md`，日志脱敏。下列项目均未执行。

- [ ] 冷启动和多次重启后 `sw_vers` 返回 27.3.1 与 26C91，记录 Darwin 与机型，核对 UFS、三卷、Data、登录、锁屏及原账户数据。检查系统没有重复崩溃、挂载失败或 IOKit 长时间等待。
- [ ] 验证横屏分辨率、60 Hz、天马边缘触控、键盘、亮度、唤醒、TurnipMetal 和回退路径。压测 GPU 与多核、温度、续航、充电和音频。
- [ ] 验证 Wi-Fi、定位、AWDL、以太网、USB 主机/设备、蓝牙配对和恢复连接。用户态服务缺失须如实记录。
- [ ] 单独验证辅助功能、录屏、麦克风及应用实际可用性，复测重启后权限保持与提示行为。不重置授权数据库，不把升级当作权限问题的保证修复。
- [ ] 验证项目更新渠道与版本显示，确认未启用不支持的 Apple 系统更新路径。旧版回退和新版本稳定性均有证据后才讨论推广或发布。
