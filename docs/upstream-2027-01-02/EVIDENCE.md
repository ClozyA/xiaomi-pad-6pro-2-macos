# 复现、合并冲突与未验证项

[结论](README.md) · [任务单](TASKS.md) · [扫描索引](SOURCES.md)

只在 source 仓库之外的研究副本应用补丁、构建主机模型。测试使用项目工具链 Python 3.13、Apple Clang 与已有 UniXNU 组件。以下“通过”只表示对应测试通过，不能用来判断平板效果。

## 1. 比较基线

| 范围 | 结果 |
|---|---|
| 开发分支 | `dev 15ad2c0`，本地 `main ce70976` 后四个提交。首轮 `6f6aaf5` 后的三个提交涉及 23 个路径。上游快照与本地均固定哈希复现 |
| 直接上游 | 初次核对 `main 2be79da`，本轮通过 GitHub 的 PR 列表和 Git 引用复核至 `2ec5059`，再按 Git 对象确认归属。首轮同平台仓库样本保持不变 |
| 共同祖先至上游 | `21513f9..2ec5059`，103 个提交，其中非合并 90 个。新增 43、修改 95 个文件，合计 +10107 / −395 行 |
| 共同祖先至本地 | 129 个提交，274 个文件发生变化。两个分支同时改 51 个文件。31 个文本冲突，20 个可自动合并。相比首轮新增冲突 `scripts/check-installer-vm.py` |
| 直接上游已发布与未发布部分 | `21513f9..521019d` 共 129 个文件。其后 `521019d..2ec5059` 再改 19 个，其中有 10 个也在前段出现。`#58` 后两次合并改了 14 个文件 |
| 公共核心和 UEFI | 构建固定 `733ec93` 和 `f8cd578`。UniXNU 主线 `c2ed8a2` 在固定值之后有 72 个提交，含设备索引与文档。uefi-sheng 头提交仍与固定值一致 |
| 限制 | 先前工作区的 UniXNU 核心及子模块有已有改动。本轮没有重置、覆盖它们，也没有在这些目录切换版本。没有全量内核、固件或安装镜像构建 |

### 复查命令

在设备仓库根目录运行以下只读比对。裸仓库放在临时目录。`ours` 对应本仓库标签 `0.4.3-pre.1`，复现时需包含该标签。上游分支前进后仍用固定哈希。最后一行返回 1 表示存在冲突。

```bash
audit=$(mktemp -d)
git clone --bare --no-hardlinks . "$audit/compare.git"
git -C "$audit/compare.git" fetch --no-tags https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos.git refs/heads/main:refs/heads/parent
ours=15ad2c0308ab673b8c2cbd8a0e9e732e5f9da7e5
theirs=2ec505949dfed30f1fa25d70a49c3917c6371324
base=$(git -C "$audit/compare.git" merge-base "$ours" "$theirs")
git -C "$audit/compare.git" rev-list --left-right --count "$ours...$theirs"
git -C "$audit/compare.git" log --oneline --first-parent "$base..$theirs"
git -C "$audit/compare.git" diff --shortstat "$base" "$theirs"
git -C "$audit/compare.git" merge-tree --write-tree --name-only "$ours" "$theirs"
```

开放 PR 分别取 `refs/pull/60/head`、`refs/pull/62/head`，核实为 [`2c31104`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/2c31104583608d883c05b6d948ee9406be44145f)、[`cb91d3f`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/cb91d3f68b501763348f5dd75512ff3baa964385)，两者和上游主线的共同祖先均为 `2ec5059`。对每个增量执行 `git merge-tree --write-tree --name-only --merge-base="$theirs" "$ours" "$pr"`。这项试算把本地缺失的上游前置改动视为本地差异，单独显示增量的整合难度。实际整合顺序会改变结果。

## 2. 能够复现的差异

### 温度分组

[liuqin.dts 第 12 行](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8475-xiaomi-liuqin.dts#L12) 引入 [sm8475.dtsi](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8475.dtsi#L6)，后者引入 [sm8450.dtsi 的热区表](https://github.com/yzddmr6/linux-sm8450-liuqin/blob/ed0dad5d20d01abae222372e5c9981069311f22f/arch/arm64/boot/dts/qcom/sm8450.dtsi#L5840-L6100)。交叉检查 [Linux 固定版本](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/arch/arm64/boot/dts/qcom/sm8450.dtsi#L5542-L6006)，控制器基址与[本地头文件](../../package/ThermalProbe.h#L38)一致，分组不一致。

| 设备树归属 | 传感器 | 本地当前分组的偏差 |
|---|---|---|
| CPUSS | tsens0 1–4 | 分给了 A510 |
| CPU4–6，A710 | tsens0 5–10 | 5–7 被分给 CPUSS |
| CPU7，X2 | tsens0 11–13 | 11–12 被分给 A710 |
| GPU | tsens0 14–15 | 被分给 X2 |
| CPU0–3，A510 | tsens1 1–4 | 被分给 GPU，另外还把 5–6 算进 GPU |

用 C11 直接调用各自的 `thermal_groups()`。32 个通道初值均为 40000 m°C，覆盖 `[0][11]=72000`、`[0][14]=95000`、`[1][1]=55000`。首轮还使用 [check-thermal-map.py](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/blob/e61e8c415f9432359c6e0ee12c638947927f9655/scripts/check-thermal-map.py) 分别编译三个版本。

| 使用的头文件 | A510 | A710 | X2 | GPU | 分组测试 | 三个无效全零状态字 |
|---|---:|---:|---:|---:|---|---|
| 本地 dev | 40 | 72 | 95 | 55 | 首处失败 `tsens0[1..4]=cpuss` | 拒绝 |
| 父项目 main | 40 | 72 | 95 | 55 | 同样失败 | 接受 |
| Turbo `e61e8c4` | 55 | 40 | 72 | 95 | 36 项通过 | 拒绝 |

表内单位为 °C。两轮本地与上游的 `ThermalProbe.h` 各自相同。第二轮重新编译主机模型，得到相同温度与无效状态字结果。读数组别进入 [ThermalProbe.cpp](../../package/ThermalProbe.cpp#L134) 和 `heatThread`。本地既有 1480 项温控规则测试通过，仍会漏掉前置映射错误。与 Turbo 比较时此头文件仅一个差异块。应保留 `dc33e1c` 的全零保护，并把文件开头沿用 SM8550 的说明一并订正。传感器实际响应与机身触感仍待本机验证。

### 音频与蓝牙

- 将上游 `scripts/check-audio-latency.py` 放入本地导出副本，真实调用 HAL 属性查询。本地失败于 `property(kAudioDevicePropertyLatency, scope) == 0`，上游通过。测试注入 14400 帧预写量，48 kHz 下为 300 ms，另加两周期后安全偏移为 15360 帧。没有测量本机播放器的真实偏移。
- 上游和本地各自的 `drivers/QcaBluetooth/tools/test-{runtime,coex,geni}.py` 均通过，旧 runtime 没测新事件。使用上游 `tests/runtime.c` 的控制器夹具，保留相同的本地特征、事件掩码、连接完成和 DLE + 2M 特征输入，去除对新私有字段的依赖，只检查输出字节与顺序。原掩码 `1f 00`，本地输出仍为 `1f 00`、共 15 字节。上游为 `5f 08`、共 38 字节，新增长度为 14、9 的两条消息，子事件依次为 `0x07`、`0x0c`。此模型没有模拟所有蓝牙外设。
- 对全新 dev 导出副本按序应用 `c001888`、`1e86d97`、`2d3c5ad` 的代码和测试差分。三个差分均可直接应用。延迟、音量、音频安全、存储以及蓝牙 runtime、coex、GENI 共 7 组通过。正式移植需手工保留并补写本地 `porting.toml`，不能把上游设备记录当成本机实测。

### 定位与天气是两个故障

- [本地扫描回调](../../package/WifiNet.cpp#L301) 只有完成事件 10，`gEvents` 仍是旧签名。缓存中的 [旧接口](https://github.com/UniXNU/Ath12kWifi/blob/aa9a1b024ffb5ca782fda6a4f43c23e32f5383af/include/nw_abi.h#L74) 使用无参回调。[247804bd 的接口](https://github.com/UniXNU/Ath12kWifi/blob/247804bdb864f8ac7c7f3f105ed00954ebaae171/include/nw_abi.h#L74-L82) 传成功标志并增加缓存更新回调。只改 pin 会引入接口不匹配。
- Dimerry 在旧接口上区分实扫和缓存命中，仍无法从无参回调分辨失败。优先按 sheng 的带成功标志接口移植，保留本地 Wi-Fi 睡眠与扫描节流。#53 的定位恢复来自其他版本的反馈，本地只确认事件差距。
- [天气云层修正 127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) 的 `userland/metal/` 部分可直接应用，但单取这部分后，`check-metal-driver.py` 的着色器检查报 `no matching literal operator for call to 'operator""h'`，281 个变体里 4 个失败。还需要 [585a264](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/585a264) 对 `Arithmetic.mm` 预期的修订，以及 [ecb9886 的主机头文件](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/conformance/host/metal_stdlib#L22) 新增的半精度字面量声明。该声明和发布记录在同一个提交中。
- **组合验证**　在导出的 `15ad2c0` 上依次加入 T02、T03 的三个差分，T04 的上述三处改动，T01 对照表和分组测试。分组 36 项、热限制 1480 项、音频四组、蓝牙三组及 Metal 驱动一组共 10 组通过。Metal 包含 20 个检查项，主机检查只覆盖语法和模型。尚未运行需 Mesa 软件 Vulkan 环境的半精度算术用例，未在本机渲染天气。另见[上游平板记录](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/521019d/reports/installer-runs.md#L652-L668)。

#### 首批试应用的复查方法

在已完成上面裸仓库步骤的 Bash 中运行。预先准备本地构建用的蓝牙源码缓存、Python 3.13 与 Apple Clang。下列操作只写临时副本。分组测试与映射来自同一对照分支，设备树交叉检查见上文。

```bash
set -euo pipefail
source_root="$PWD"
repo="$audit/compare.git"
pilot="$audit/pilot"
mkdir -p "$pilot"
git -C "$repo" archive "$ours" | tar -xf - -C "$pilot"
git -C "$repo" fetch --no-tags https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo.git e61e8c415f9432359c6e0ee12c638947927f9655
(
  cd "$pilot"
  for rev in c001888 1e86d97 2d3c5ad
  do
    git -C "$repo" diff "$rev^" "$rev" -- . ':(exclude)porting.toml' | git apply -
  done
  git -C "$repo" diff 127366b^ 127366b -- userland/metal | git apply -
  git -C "$repo" diff 585a264^ 585a264 -- userland/metal/tests/conformance/cases/Arithmetic.mm | git apply -
  git -C "$repo" diff ecb9886^ ecb9886 -- userland/metal/tests/conformance/host/metal_stdlib | git apply -
  git -C "$repo" diff "$ours" e61e8c4 -- package/ThermalProbe.h | git apply -
  git -C "$repo" show e61e8c4:scripts/check-thermal-map.py > scripts/check-thermal-map.py
  mkdir -p drivers/QcaBluetooth/out
  cp -R "$source_root/drivers/QcaBluetooth/out/linux" drivers/QcaBluetooth/out/
  for test in scripts/check-{thermal-map,heat-limit,audio-latency,audio-volume,audio-safety,audio-storage,metal-driver}.py drivers/QcaBluetooth/tools/test-{runtime,geni,coex}.py
  do
    python3.13 -B "$test"
  done
)
```

<a id="charging"></a>

### 单系统关机充电与安装恢复

[最终合入差分](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/compare/17d3f3a...2ec505949dfed30f1fa25d70a49c3917c6371324) 包含 #48 及续装判断的修订。没有 `userdata` 且仍有原启动镜像时设置 `charger_only`。普通开机不列安卓，充电启动才交给它。有 `userdata` 的双系统仍保留安卓。旧单系统若已丢失该镜像，更新无法补出充电画面。

| 试验 | 观察 | 对 T19 的影响 |
|---|---|---|
| 上游 `check-start-stage.py` | QEMU 9.2.0 下 20 个场景通过。仅充电镜像在普通开机等待，充电启动进入安卓，缺镜像时等待 | 核对的是入口选择，未显示真实充电 UI |
| 原样的上游安装器测试 | Apple 主机 `crowded()` 遇到 `[Errno 40] Message too long` 并超时。只增大发送缓冲后遇到 `[Errno 55] No buffer space available` | 保留本地同时设置两个缓冲区的测试。使用本地 macOS 兼容工具、liblzfse 及工具链库路径后，原 dev 安装器检查通过 |
| 直接使用自动合并的安装器测试 | 取合并树的 `start.c`、`setup.py`、`bootimage.py`、`check-start-stage.py` 和 `check-installer.py`，其余保持 dev。测试因期待已能识别 16 GB 而失败，输出 `14680064 KiB … 14.0 GB 内存（没见过）` | 属于 T20 前置条件。`setup.py` 单独 `git apply --check` 在第 541 行失败，三方合并能处理该处 |
| 限定到充电增量 | 保留前四个文件，`check-installer.py` 从 dev 仅应用 `17d3f3a..2ec5059` 的差分。QEMU 24 个启动场景通过，含 `update-pre`。安装器 14 组通过，含 115 种 seed 尺寸、单系统恢复、断点和损坏输入检查 | 复现时在隔离副本运行 `check-installer.py --core ../UniXNU --seed ../pack/seed`，核心固定在 `733ec93`。模拟断流产生的 `BrokenPipeError` 后测试完成且退出码为 0。未跑完整安装器虚拟机或写入设备 |

确认迁移时仍须单独处理 `check-installer-vm.py` 的文本冲突。上游把 `restore-single` 改为走 `restore`，不应删掉本地对缺原镜像旧机的单独覆盖。保留 `15ad2c0` 的损坏样本断点隔离。

### 144 Hz 命令失败和 8 GB 外屏共用内存

1. [#59 的发送逻辑](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/LiuqinPanelRate.cpp#L217-L273) 先保存页面中的 6 个字，写入 24 字节的命令并读回。仅在 `done` 成立时恢复原内容。读回不一致、发送未完成是两条不同的失败路径。
2. 在[主机模型的超时用例](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-panel-rate.py#L222-L226)中，设 `gSettingLost = true` 之前写入 `gPage[3] = 0x1234`。在原断言之后、清除 `gSettingLost` 前读取该字。原断言通过，设置请求回退到 120 Hz，锁存次数不变，但该字变为 `0xffff00b3`。作为对照，原有 8 GB 成功用例验证 `0x1234` 能恢复。超时试验使用默认布局，不能据此断言 8 GB 设备出现了实际故障。
3. [#62 的外屏初始化](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/cb91d3f68b501763348f5dd75512ff3baa964385/package/ShengExternalDisplay.cpp#L400-L436) 在未开启地址翻译、页面未分配给内核的路径，将 `[0xF4000000, 0xF8000000)` 共 64 MiB 清零，再按每 MiB 一个字读写检测。命令页 `0xF5FFF000` 在第一块 32 MiB 缓冲区尾部，普通 3840×2160×4 画面只有 33177600 字节，够不到命令页。需查的是整块清零与命令在途是否可能重叠。未复现并发覆盖或实机花屏。
4. **取舍**　建议在失败后暂停复用该页，直至能证明 DMA 完成或停止。不能在未确认停用时强制写回。先核对保留区、初始化顺序和互斥，再决定是否采用 T18 和 T36。保护范围不能仅凭“不是内核的页”确定。

### 两个开放 PR 的增量

| 范围 | 真实结果 | 建议 |
|---|---|---|
| [#60](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/60) 手写笔 | 39 个文件，+2718/−107。首轮 `74e51b1` 的 37270 项只覆盖旧版。当前 `2c31104` 原样跑 `check-keyboard.py` 在 Apple 链接阶段缺 `_sheng_battery_pen_docked`，去掉 `-Dweak_import=weak` 仍失败 | [设备代码](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2c31104583608d883c05b6d948ee9406be44145f/package/ShengBattery.cpp#L792) 已定义该函数。问题出在独立测试未提供模拟，不能据此判断设备驱动链接失败 |
| #60 隔离验证 | 只改 `package/tests/liuqin_pen_host.cpp`，给吸附状态加可切换的模拟值和 4 个断言，覆盖吸附悬停不发事件、笔尖实触仍发事件。恢复原测试脚本后整组通过，笔输入 37306 项，另有配对策略测试通过。电量 2274 项、状态栏 144 项和面板模型通过 | [上游测试计划](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2c31104583608d883c05b6d948ee9406be44145f/reports/stylus-test.md) 记录了早期测试镜像的 60/120 Hz 结果。新的蓝牙侧键、配对、吸附电量和 144 Hz 下自动调速仍需验证 |
| [#62](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/62) 外屏 | 12 个文件，+361/−33，包含三项改动。显示主机检查和管线模型通过，管线 18077 项 | 需先完成上面的地址审计 |
| #62 无线 | 使用固定 `aa9a1b0` 的头文件后，AWDL 主机检查 1657 项和静态检查通过。恢复 32 项、重排检查通过 | [接收环改动](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/cb91d3f68b501763348f5dd75512ff3baa964385/drivers/LiuqinWifi/ath11k/awdl/awdl_rx.inc#L371-L447) 尚未证实能解决 DHCP 故障。未做无线驱动整包编译 |
| #60 与 #62 菜单栏 | 两个 PR 和本地的三套补丁链分别在 ErhaiStatus `ca10527` 应用成功。#62 状态检查 142 项通过。本地 0001–0014 后试接笔电量补丁通过，紧凑布局报 `src/Prefs.m:14`。先用任一 PR 的补丁链再加本地 0010–0014 均报 `src/main.m:261` | 先保留本地常驻、睡眠、更新功能，再接笔电量，单独改写紧凑布局。未编译合并版 UI |

独立增量冲突路径如下，未加到主线 31 个文件内。

- **#60 共 10 个**　`README.md`、`package/BootDiagExport.c`、`package/LiuqinPanelRate.cpp`、`package/TouchProbe.cpp`、`porting.toml`、`scripts/build-wifi-userspace.py`、`scripts/check-keyboard.py`、`scripts/check-panel-rate.py`、`status/README.md`、`status/profile.json5`。
- **#62 共 4 个**　`README.md`、`docs/BUILD.md`、`porting.toml`、`status/README.md`。

## 3. 主机验证与隐藏冲突

首轮在 `6f6aaf5` 和 `2be79da` 上建立对照。第二轮复核本地新增改动、上游 #59、#61 以及两个开放 PR。面板和外屏测试沿用下述编译器包装。未重跑的组件以首轮记录为准。


| 范围 | 实际运行与结果 | 决策 |
|---|---|---|
| CPU 调度补丁 | 将已有构建缓存 `xnu-work/osfmk/kern` 的三个调度文件复制出来。对上游 `liuqin-cpu-topology.patch` 执行 `git apply --check` 在 `sched_prim.c:473`、`sched_rt.c:1085` 失败。跳过它后，background-spill、default-spill、default-steal 按序应用成功 | 现有源码已按 A710 4–6 核处理。保留本地拓扑，在干净 XNU 上重新验证完整补丁链。缓存检查只证明局部适用性 |
| 刷新率 | 从 GopFramebuffer `53f49cd` 导出原始底本，依次应用本地 0001–0005 成功，再接上游 `0005-refresh-rates.patch` 报 `NativeLegacyDisplay.cpp:406: patch does not apply` | 不靠改编号解决。保留等待 GPU 的修正，重写运行时与启动刷新率的共用入口 |
| Mesa | 在含本地 A730 禁用 alias.tex 处理的 Mesa 树上，对上游 0030 渲染选择补丁执行 `git apply --check` 通过 | 这两份 0030 内容不同。整理 `series` 后一起重建，不能简单二选一 |
| 视频 | 上游 `check-video.py --smmu ../UniXNU/kits/ArmSmmu4K` 使用 `3944d59` 和设备补丁通过。覆盖时钟、SMMU、内存、队列、H.264/HEVC/VP9、2880×1800 编码和并发会话。ASan/UBSan 模型无报错 | 同一设备补丁在 QcomIris `9ed2ac7` 上对 `QcomIrisCore.h`、`IrisCore.c`、`IrisHfi.c`、`IrisSession.c` 均不能应用。首轮固定旧组合 |
| 两边 GPU core | 本地 `check-gpu-core.py --unixnu …` 通过。上游在 macOS 报 `symbol '__ZN9IOSurface25deviceCacheForAcceleratorEPvjj' is already defined`。只将其测试模型换成本地 `IOSurfaceModel.h`，device 和 hand-over 均通过 | 保留本地 Mach-O 测试修正。属于主机测试移植问题，未据此推断设备驱动崩溃 |
| Metal | 两边各自的 `check-metal-driver.py` 通过。本地输出 20 项，上游 9 项，后者含 drawing choice | 取并集，不能用数量直接判断哪边更好。未编译完整 TurnipMetal.bundle |
| 上游 CPU、面板、DP | 原样运行时 Apple Clang 因不支持 `-Wno-volatile`、`-Wno-nonnull-compare`、`-Wno-changes-meaning` 中的对应选项而失败。在临时编译器包装脚本仅移除这三个参数，保留 `-Werror`。重跑 `check-cpu-levels.py`、`check-panel-rate.py`、`check-sheng-dp-host.py` 通过。#59 面板模型也通过 | 需正式做编译器参数探测。双屏策略在上游 CPU 模型中等待下降但耗能估算上升，不能把模型当设备节电结果 |
| 上游 USB 与调频 | `check-usb-host.py` 通过，含 396 项组合 PHY 检查、45 项角色检查。GPU levels 61366 项、heat limit 30 项通过 | 仍无本地 USB 3 真实协商和稳定性数据 |
| 本地调度与待机 | `check-{sched-topology,input-boost,gpu-feedback,gpu-hfi,gpu-levels,heat-limit,memory-speed,sleep,screen-off-policy,touch-doze,refresh}.py` 通过。含 16 种大核子集、61457 项 GPU 档位和 127865 项睡眠检查 | 保留本地短按补睡、DDR 重试、无效温度处理与触摸 doze。没有验证实际耗电 |
| 本地其他 | `check-{usb-dock,wifi-published-address,wifi-scan,location-fallback,status}.py` 通过，含 283 项状态检查 | 模拟位置测试无法证明真实定位恢复 |
| 当前本地复测 | `check-{cpufreq-idle,sleep,sleep-diagnostics,l3-sleep-power,memory-speed,gpu-levels,heat-limit,status,sheng-dp-host}.py` 9 组全部通过，睡眠 127874 项、状态 286 项 | 保留 `ec5f197` 的熄屏轮询退避、双电量计诊断和 `0dad0cf` 的固定版本 GOP 槽位检查。实际耗电未测 |

## 4. 逐文件分配与增量来源

138 行依据 `git diff --numstat 21513f9 2ec5059`、非合并提交日志和 `merge-tree` 结果生成。额外取 `17d3f3a..1db19c9` 补全只在合并过程中改动的 `scripts/check-installer-vm.py` 等路径。冲突文件排在最前面。“自动”表示两边都改过且 Git 能自动合并。“单边”表示本地相对共同祖先没有修改该路径。即使是单边新增的补丁，也要在目标源码上复验。

点击路径查看本次比较的最终版本。提交列列出该路径最近的非合并提交或引入最终变更的合并提交，方便追溯，**不是逐文件摘取指令**。任务列标注负责范围，文档和移植记录应随所属功能更新。T26 对看门狗退避只做兼容性验证。

### 文本冲突（31）

| 路径 | 增行 | 删行 | 最近提交 | 关联任务 |
|---|---:|---:|---|---|
| [`README.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/README.md) | 13 | 8 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | 分项更新记录 |
| [`board.toml`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/board.toml) | 4 | 1 | [7d8f491](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7d8f491) | [T07](TASKS.md#t07) · [T17](TASKS.md#t17) |
| [`docs/AGENT-INSTALL.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/docs/AGENT-INSTALL.md) | 2 | 2 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | 分项更新记录 |
| [`docs/BUILD.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/docs/BUILD.md) | 10 | 4 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | 分项更新记录 |
| [`docs/INSTALL.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/docs/INSTALL.md) | 6 | 5 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | 分项更新记录 |
| [`drivers/LiuqinAdreno/GpuLevelPolicy.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinAdreno/GpuLevelPolicy.h) | 17 | 0 | [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) | [T12](TASKS.md#t12) |
| [`drivers/LiuqinAdreno/PongAdrenoPlatform.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinAdreno/PongAdrenoPlatform.cpp) | 61 | 6 | [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) | [T12](TASKS.md#t12) |
| [`drivers/LiuqinGpu/core/GpuUserClient.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/core/GpuUserClient.cpp) | 52 | 11 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) · [T10](TASKS.md#t10) |
| [`drivers/LiuqinGpu/tests/test_gpu_device.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/tests/test_gpu_device.cpp) | 12 | 4 | [ecb9886](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ecb9886) | [T09](TASKS.md#t09) · [T13](TASKS.md#t13) |
| [`drivers/QcomDwc3/QcomDwc3.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/QcomDwc3.cpp) | 320 | 82 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`drivers/QcomDwc3/README.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/README.md) | 9 | 4 | [ecb9886](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ecb9886) | [T06](TASKS.md#t06) |
| [`package/CpuFreqProbe.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/CpuFreqProbe.cpp) | 188 | 7 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) · [T10](TASKS.md#t10) |
| [`package/HeatLimit.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/HeatLimit.h) | 33 | 3 | [461a0d3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/461a0d3) | [T01](TASKS.md#t01) · [T11](TASKS.md#t11) · [T12](TASKS.md#t12) |
| [`package/LiuqinStatus.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/LiuqinStatus.cpp) | 4 | 3 | [7d8f491](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7d8f491) | [T17](TASKS.md#t17) |
| [`package/ThermalProbe.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/ThermalProbe.cpp) | 21 | 5 | [c47a44f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/c47a44f) | [T01](TASKS.md#t01) · [T10](TASKS.md#t10) · [T11](TASKS.md#t11) · [T12](TASKS.md#t12) |
| [`package/TouchReload.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/TouchReload.h) | 12 | 6 | [0ff39bf](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/0ff39bf) | [T26](TASKS.md#t26) |
| [`package/tests/touch_reload_host.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/tests/touch_reload_host.c) | 9 | 0 | [0ff39bf](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/0ff39bf) | [T26](TASKS.md#t26) |
| [`porting.toml`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/porting.toml) | 53 | 26 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | 分项更新记录 |
| [`scripts/build-liuqin-gop-display-27.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/build-liuqin-gop-display-27.py) | 38 | 3 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T07](TASKS.md#t07) · [T09](TASKS.md#t09) · [T10](TASKS.md#t10) · [T17](TASKS.md#t17) |
| [`scripts/check-gpu-levels.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-gpu-levels.py) | 5 | 0 | [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) | [T12](TASKS.md#t12) |
| [`scripts/check-heat-limit.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-heat-limit.py) | 46 | 1 | [461a0d3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/461a0d3) | [T01](TASKS.md#t01) · [T11](TASKS.md#t11) · [T12](TASKS.md#t12) |
| [`scripts/check-installer-vm.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-installer-vm.py) | 5 | 27 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) |
| [`scripts/check-metal-driver.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-metal-driver.py) | 2 | 1 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T13](TASKS.md#t13) · [T16](TASKS.md#t16) |
| [`userland/metal/README.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/README.md) | 8 | 4 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) · [T16](TASKS.md#t16) |
| [`userland/metal/backend/screen.cc`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/backend/screen.cc) | 42 | 23 | [b721a80](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/b721a80) | [T09](TASKS.md#t09) |
| [`userland/metal/driver/Device.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Device.h) | 1 | 0 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) |
| [`userland/metal/driver/Device.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Device.mm) | 13 | 0 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) |
| [`userland/metal/driver/Plugin.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Plugin.mm) | 19 | 9 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) · [T16](TASKS.md#t16) |
| [`userland/metal/driver/Submissions.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Submissions.mm) | 1 | 0 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) · [T15](TASKS.md#t15) |
| [`userland/metal/mesa/series`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/mesa/series) | 1 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/tests/backend/backend_test.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/backend/backend_test.cpp) | 30 | 7 | [b721a80](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/b721a80) | [T09](TASKS.md#t09) · [T16](TASKS.md#t16) |

### 自动（20）

| 路径 | 增行 | 删行 | 最近提交 | 关联任务 |
|---|---:|---:|---|---|
| [`drivers/LiuqinGpu/LiuqinGpuStart.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/LiuqinGpuStart.cpp) | 6 | 1 | [7bb552e](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7bb552e) | [T10](TASKS.md#t10) · [T16](TASKS.md#t16) |
| [`drivers/LiuqinGpu/core/GpuDevice.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/core/GpuDevice.h) | 3 | 3 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`drivers/LiuqinGpu/core/GpuResidency.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/core/GpuResidency.cpp) | 4 | 4 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`firmware/StartStage/start.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/firmware/StartStage/start.c) | 25 | 5 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) |
| [`hal/ShengAudioPlugIn.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/hal/ShengAudioPlugIn.c) | 10 | 3 | [c001888](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/c001888) | [T02](TASKS.md#t02) |
| [`installer/tablet/bootimage.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/installer/tablet/bootimage.py) | 6 | 3 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) · [T20](TASKS.md#t20) |
| [`installer/tablet/setup.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/installer/tablet/setup.py) | 7 | 5 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) |
| [`package/BootDiagExport.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/BootDiagExport.c) | 90 | 4 | [bbf296b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/bbf296b) | [T08](TASKS.md#t08) · [T10](TASKS.md#t10) · [T11](TASKS.md#t11) · [T17](TASKS.md#t17) |
| [`package/BootLog.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/BootLog.c) | 5 | 4 | [1a3412b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1a3412b) | [T08](TASKS.md#t08) |
| [`package/LegacyDisplayProbe.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/LegacyDisplayProbe.cpp) | 3 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`scripts/build-mac.sh`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/build-mac.sh) | 7 | 4 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`scripts/check-installer.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-installer.py) | 21 | 9 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) · [T20](TASKS.md#t20) |
| [`scripts/check-liuqin.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-liuqin.py) | 5 | 0 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`scripts/check-sheng-dp-host.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-sheng-dp-host.py) | 76 | 0 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) · [T13](TASKS.md#t13) |
| [`scripts/check-start-stage.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-start-stage.py) | 3 | 0 | [1db19c9](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1db19c9) | [T19](TASKS.md#t19) |
| [`scripts/liuqin_variant.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/liuqin_variant.py) | 9 | 8 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T07](TASKS.md#t07) · [T20](TASKS.md#t20) |
| [`userland/metal/backend/adreno.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/backend/adreno.h) | 11 | 4 | [b721a80](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/b721a80) | [T09](TASKS.md#t09) · [T16](TASKS.md#t16) |
| [`userland/metal/backend/memory.cc`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/backend/memory.cc) | 1 | 1 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`userland/metal/driver/Pipeline.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Pipeline.mm) | 1 | 0 | [3c6ebec](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/3c6ebec) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Texture.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Texture.mm) | 3 | 0 | [e2e1b90](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/e2e1b90) | [T16](TASKS.md#t16) |

### 单边（87）

| 路径 | 增行 | 删行 | 最近提交 | 关联任务 |
|---|---:|---:|---|---|
| [`drivers/LiuqinGpu/core/gpu_abi.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/core/gpu_abi.h) | 22 | 12 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) · [T16](TASKS.md#t16) |
| [`drivers/LiuqinGpu/tests/GpuRig.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinGpu/tests/GpuRig.h) | 3 | 3 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`drivers/LiuqinVideo/LICENSE`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LICENSE) | 51 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LICENSE-GPL-2.0-only`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LICENSE-GPL-2.0-only) | 338 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LiuqinVideo.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideo.cpp) | 978 | 0 | [9f15670](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9f15670) | [T07](TASKS.md#t07) · [T08](TASKS.md#t08) |
| [`drivers/LiuqinVideo/LiuqinVideoCc.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoCc.c) | 328 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LiuqinVideoCc.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoCc.h) | 65 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LiuqinVideoSecure.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoSecure.h) | 66 | 0 | [7130086](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7130086) | [T08](TASKS.md#t08) |
| [`drivers/LiuqinVideo/LiuqinVideoSmmu.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoSmmu.c) | 102 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LiuqinVideoSmmu.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoSmmu.h) | 44 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/LiuqinVideoToolbox.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/LiuqinVideoToolbox.cpp) | 14 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`drivers/LiuqinVideo/README.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/README.md) | 54 | 0 | [dfbbf02](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/dfbbf02) | [T07](TASKS.md#t07) · [T08](TASKS.md#t08) |
| [`drivers/LiuqinVideo/tests/video_platform.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/LiuqinVideo/tests/video_platform.c) | 216 | 0 | [7130086](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7130086) | [T07](TASKS.md#t07) · [T08](TASKS.md#t08) |
| [`drivers/QcaBluetooth/src/qbt_core.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcaBluetooth/src/qbt_core.c) | 99 | 4 | [2d3c5ad](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2d3c5ad) | [T03](TASKS.md#t03) |
| [`drivers/QcaBluetooth/src/qbt_internal.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcaBluetooth/src/qbt_internal.h) | 6 | 0 | [2d3c5ad](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2d3c5ad) | [T03](TASKS.md#t03) |
| [`drivers/QcaBluetooth/tests/runtime.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcaBluetooth/tests/runtime.c) | 46 | 1 | [2d3c5ad](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2d3c5ad) | [T03](TASKS.md#t03) |
| [`drivers/QcomDwc3/LiuqinQmpUsb3.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/LiuqinQmpUsb3.h) | 39 | 0 | [ab886e4](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ab886e4) | [T06](TASKS.md#t06) |
| [`drivers/QcomDwc3/PortRole.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/PortRole.h) | 34 | 0 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`drivers/QcomDwc3/tests/combo_phy.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/tests/combo_phy.cpp) | 76 | 0 | [ab886e4](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ab886e4) | [T06](TASKS.md#t06) |
| [`drivers/QcomDwc3/tests/port_role.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/drivers/QcomDwc3/tests/port_role.cpp) | 28 | 0 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`firmware/README.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/firmware/README.md) | 2 | 1 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`installer/tablet/model.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/installer/tablet/model.py) | 2 | 1 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`package/CpuLevelPolicy.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/CpuLevelPolicy.h) | 143 | 0 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) · [T10](TASKS.md#t10) |
| [`package/ExternalFrames.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/ExternalFrames.h) | 133 | 0 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`package/LiuqinPanelRate.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/LiuqinPanelRate.cpp) | 483 | 0 | [30d72a7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/30d72a7) | [T17](TASKS.md#t17) · [T18](TASKS.md#t18) · [T34](TASKS.md#t34) |
| [`package/LiuqinPanelRate.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/LiuqinPanelRate.h) | 155 | 0 | [9f877ba](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9f877ba) | [T17](TASKS.md#t17) · [T18](TASKS.md#t18) |
| [`package/ShengDp.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/ShengDp.cpp) | 5 | 1 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`package/ShengDpCore.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/ShengDpCore.h) | 9 | 0 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`package/ShengExternalDisplay.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/ShengExternalDisplay.cpp) | 116 | 15 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) · [T36](TASKS.md#t36) |
| [`package/tests/sheng_dp_core_host.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/package/tests/sheng_dp_core_host.c) | 12 | 0 | [68317aa](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/68317aa) | [T06](TASKS.md#t06) |
| [`patches/gopframebuffer/0005-refresh-rates.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/gopframebuffer/0005-refresh-rates.patch) | 182 | 0 | [0ce48c7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/0ce48c7) | [T17](TASKS.md#t17) · [T18](TASKS.md#t18) |
| [`patches/qcom-iris/0001-vpu20-sm8475.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/qcom-iris/0001-vpu20-sm8475.patch) | 2086 | 0 | [dfbbf02](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/dfbbf02) | [T07](TASKS.md#t07) · [T08](TASKS.md#t08) |
| [`patches/xnu-12377/liuqin-background-spill.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/xnu-12377/liuqin-background-spill.patch) | 83 | 0 | [461a0d3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/461a0d3) | [T11](TASKS.md#t11) |
| [`patches/xnu-12377/liuqin-cpu-topology.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/xnu-12377/liuqin-cpu-topology.patch) | 61 | 0 | [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) | [T11](TASKS.md#t11) |
| [`patches/xnu-12377/liuqin-default-spill.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/xnu-12377/liuqin-default-spill.patch) | 98 | 0 | [c47a44f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/c47a44f) | [T11](TASKS.md#t11) |
| [`patches/xnu-12377/liuqin-default-steal.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/xnu-12377/liuqin-default-steal.patch) | 89 | 0 | [bbf296b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/bbf296b) | [T11](TASKS.md#t11) |
| [`patches/xnu-12377/series`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/patches/xnu-12377/series) | 4 | 0 | [bbf296b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/bbf296b) | [T11](TASKS.md#t11) |
| [`proprietary-files.txt`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/proprietary-files.txt) | 3 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`reports/installer-runs.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/reports/installer-runs.md) | 334 | 0 | [30d72a7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/30d72a7) | 分项更新记录 |
| [`reports/onepluspad-gap.md`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/reports/onepluspad-gap.md) | 4 | 4 | [30d72a7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/30d72a7) | 分项更新记录 |
| [`scripts/build-liuqin-adreno-kits.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/build-liuqin-adreno-kits.py) | 1 | 0 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`scripts/check-audio-latency.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-audio-latency.py) | 45 | 0 | [1e86d97](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/1e86d97) | [T02](TASKS.md#t02) |
| [`scripts/check-cpu-levels.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-cpu-levels.py) | 337 | 0 | [7ed29e7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7ed29e7) | [T09](TASKS.md#t09) · [T10](TASKS.md#t10) · [T13](TASKS.md#t13) |
| [`scripts/check-panel-rate.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-panel-rate.py) | 288 | 0 | [30d72a7](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/30d72a7) | [T13](TASKS.md#t13) · [T17](TASKS.md#t17) · [T18](TASKS.md#t18) · [T34](TASKS.md#t34) |
| [`scripts/check-usb-host.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-usb-host.py) | 5 | 3 | [ab886e4](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ab886e4) | [T06](TASKS.md#t06) |
| [`scripts/check-video.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/check-video.py) | 95 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`scripts/compare-sched.sh`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/compare-sched.sh) | 52 | 0 | [d3f22f3](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/d3f22f3) | [T10](TASKS.md#t10) |
| [`scripts/hw-encoder-test/encode.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/hw-encoder-test/encode.c) | 122 | 0 | [22031c8](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/22031c8) | [T08](TASKS.md#t08) |
| [`scripts/hw-encoder-test/run.sh`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/hw-encoder-test/run.sh) | 52 | 0 | [9f15670](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9f15670) | [T08](TASKS.md#t08) |
| [`scripts/liuqin_video_sources.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/liuqin_video_sources.py) | 59 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`scripts/package.sh`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/package.sh) | 6 | 5 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`scripts/stage-liuqin-video-firmware.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/scripts/stage-liuqin-video-firmware.py) | 53 | 0 | [9ce6601](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/9ce6601) | [T07](TASKS.md#t07) |
| [`userland/metal/SurfacePixels.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/SurfacePixels.h) | 3 | 5 | [c5620eb](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/c5620eb) | [T16](TASKS.md#t16) |
| [`userland/metal/backend/device.cc`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/backend/device.cc) | 7 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/compiler/builtins.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/builtins.cpp) | 4 | 3 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T04](TASKS.md#t04) |
| [`userland/metal/compiler/machine_code.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/machine_code.cpp) | 2 | 9 | [ce6a637](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ce6a637) | [T16](TASKS.md#t16) |
| [`userland/metal/compiler/precise.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/precise.cpp) | 11 | 0 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T04](TASKS.md#t04) |
| [`userland/metal/compiler/precise.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/precise.h) | 4 | 0 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T04](TASKS.md#t04) |
| [`userland/metal/compiler/read_ahead.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/read_ahead.cpp) | 155 | 0 | [332e3f0](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/332e3f0) | [T16](TASKS.md#t16) |
| [`userland/metal/compiler/read_ahead.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/read_ahead.h) | 15 | 0 | [ce6a637](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ce6a637) | [T16](TASKS.md#t16) |
| [`userland/metal/compiler/translator.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/compiler/translator.cpp) | 6 | 2 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T04](TASKS.md#t04) |
| [`userland/metal/driver/Arguments.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Arguments.h) | 8 | 8 | [e2e1b90](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/e2e1b90) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/ComputeEncoder.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/ComputeEncoder.mm) | 7 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/DrawingChoice.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/DrawingChoice.h) | 108 | 0 | [71d79bb](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/71d79bb) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Draws.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Draws.h) | 1 | 0 | [e2e1b90](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/e2e1b90) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Draws.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Draws.mm) | 21 | 0 | [7836064](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7836064) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/PassLog.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/PassLog.h) | 35 | 0 | [2c40415](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/2c40415) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/PassLog.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/PassLog.mm) | 141 | 0 | [62ac821](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/62ac821) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Pipeline.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Pipeline.h) | 1 | 0 | [3c6ebec](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/3c6ebec) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Recording.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Recording.h) | 10 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Recording.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Recording.mm) | 16 | 1 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/RenderPass.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/RenderPass.h) | 10 | 0 | [7836064](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7836064) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/RenderPass.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/RenderPass.mm) | 63 | 0 | [71d79bb](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/71d79bb) | [T16](TASKS.md#t16) |
| [`userland/metal/driver/Texture.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/driver/Texture.h) | 1 | 0 | [e2e1b90](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/e2e1b90) | [T16](TASKS.md#t16) |
| [`userland/metal/mesa/0030-tu-Let-the-caller-ask-how-a-render-pass-is-drawn.patch`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/mesa/0030-tu-Let-the-caller-ask-how-a-render-pass-is-drawn.patch) | 70 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/mesa/0030-tu-Let-the-caller-ask-how-a-render-pass-is-drawn.patch.license`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/mesa/0030-tu-Let-the-caller-ask-how-a-render-pass-is-drawn.patch.license) | 1 | 0 | [46b2f2d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/46b2f2d) | [T16](TASKS.md#t16) |
| [`userland/metal/tests/backend/fake_kernel.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/backend/fake_kernel.cpp) | 7 | 5 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`userland/metal/tests/backend/fake_kernel.h`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/backend/fake_kernel.h) | 1 | 0 | [f3d540d](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/f3d540d) | [T09](TASKS.md#t09) |
| [`userland/metal/tests/compiler/check_libraries.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/compiler/check_libraries.py) | 8 | 2 | [7951527](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/7951527) | [T16](TASKS.md#t16) |
| [`userland/metal/tests/compiler/test_builtins.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/compiler/test_builtins.py) | 15 | 0 | [127366b](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/127366b) | [T04](TASKS.md#t04) |
| [`userland/metal/tests/compiler/test_read_ahead.py`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/compiler/test_read_ahead.py) | 74 | 0 | [ce6a637](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ce6a637) | [T16](TASKS.md#t16) |
| [`userland/metal/tests/compiler/translate.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/compiler/translate.cpp) | 36 | 0 | [ce6a637](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ce6a637) | [T16](TASKS.md#t16) |
| [`userland/metal/tests/conformance/cases/Arithmetic.mm`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/conformance/cases/Arithmetic.mm) | 10 | 0 | [585a264](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/585a264) | [T04](TASKS.md#t04) |
| [`userland/metal/tests/conformance/host/metal_stdlib`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/conformance/host/metal_stdlib) | 1 | 0 | [ecb9886](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/ecb9886) | [T04](TASKS.md#t04) · [T13](TASKS.md#t13) |
| [`userland/metal/tests/drawing_choice.cpp`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/userland/metal/tests/drawing_choice.cpp) | 86 | 0 | [71d79bb](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/71d79bb) | [T16](TASKS.md#t16) |
| [`variants/16gb.toml`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/variants/16gb.toml) | 12 | 0 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
| [`variants/16gb/MemoryMapLib.c`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/blob/2ec505949dfed30f1fa25d70a49c3917c6371324/variants/16gb/MemoryMapLib.c) | 96 | 0 | [6eda23f](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/commit/6eda23f) | [T20](TASKS.md#t20) |
