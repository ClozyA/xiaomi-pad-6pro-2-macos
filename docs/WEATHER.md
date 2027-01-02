# 天气定位与动画排查

依据是机主提供的 0.1.8-clozya 日志（26C5035r，gpu-turnip=1）。本次只做源码和主机验证，没有启动设备。

## 定位

Weather 已授权，locationd 与定位服务交换过数据。HTTP 400 能证明端点可达，不能证明定位请求有效或服务端返回了坐标。2–19 ms 失败符合本地快速失败，也可能是前一次失败后的退避。06:03:44 的三信道扫描说明并非从此完全停止扫描。

CLPlatformInfo 查询 IsVirtualDevice。原名单没有 locationd，现将它加入 macOS 的 vmm-hide。核心补丁以 proc_best_name 匹配，256 字节缓冲区为末尾零预留 1 字节，当前名单占 210/255 字节。其他进程读到 1 仍属预期。尚无证据证明 IsVirtualDevice 只取决于这个 sysctl，也未证实该分支拒绝定位。

### Wi-Fi 审核

- WifiNet.cpp 和 WifiScan.h 将类型 3 当作缓存查询。类型 2 仍受正常策略约束。请求 10 和 86 的信道表按 2.4/5 GHz 标记转 MHz、去重。1、6、11 对应 2412、2437、2462 MHz，并不涵盖附近所有 AP。
- WifiScanPolicy.h 在有历史结果时保护关联过程和入网后 15 秒。稳定连接下，20 秒内扫过全部所需信道可复用结果。省电条件下另有全局 60 秒限制，可能挡住不同信道的请求。扫描合并也不保证访问新增信道。缓存应答延迟约 2 秒，与本例 125 ms 不符。
- 结果按 BSS 遍历，超过 60000 ms 的跳过。WifiScanResult.h 用连续时钟纳秒减去 age_ms 换算的纳秒，时间戳位于 0x8d0。缓存计数本身不保证新鲜，不能把旧结果重打当前时间。6 个历史 BSS 不能推导出特定三信道应返回 6 个。
- LiuqinWifi 的常规 ath11k 参数由 scripts/build-liuqin-ath11k.py 修改，主动/被动驻留 30/105 ms，保守自适应。AWDL 使用独立参数。111 ms 和 442 ms 没有表明这两次扫描超时。未找到能解释本次单结果的确定性丢弃，保留无线策略。主机测试仅覆盖请求解析、信道、普通限流和年龄，不模拟固件、全局省电判断或定位服务。

## 半精度除法与透明云层（#30）

天气着色器用 `max(alpha, 0x1p-16h)` 避免除零。A730 会将半精度非正规数当作零，完全透明处仍可能除零，颜色与透明度相乘后得到 NaN。TurnipMetal 现在把加法和取最大值中的正半精度非正规常量逐分量提高到最小正规值 2⁻¹⁴。零、负值、普通精度和动态输入保持原样。即使允许快速倒数，半精度除法也先转为 float 计算再舍入到 half。保留本地 A730 禁用 `alias.tex` 的 0030 补丁和 m2v 回退。

2027 年 1 月 2 日在 macOS 主机上验证了以下路径。

- `scripts/check-metal-driver.py` 的 20 项检查通过。编译器测试环境加载修改后的 TurnipMetal 编译器，在 Mesa Lavapipe 上执行 NIR，`tests/compiler/test_builtins.py` 的 19 个用例全部通过，包含标量、向量、透明像素、零、负值及普通精度。
- 用 Metal 工具链从 `Gpu.mm` 前导代码和 `Arithmetic.mm` 的 `arithmetic.halves-beside-zero` 三条表达式生成 AIR。用相同的 `operands()` 和三个缓冲区，经上述编译器和 Lavapipe 路径执行，512 组结果均为 `(0, 1, 1)`，透明像素颜色为零。另用项目的 LLVM 21.1.8 重建 arm64e 编译器，临时驱动包签名校验通过，编译器缓存标识已变化。
- 直接在 Mac 系统默认 Metal 设备上运行同名用例失败，透明像素返回 `0x7e00`（NaN），上界比较返回 0。该路径使用系统编译器。保留用例预期，平板上的 A730 渲染效果仍待验证。

## XR 渲染

RenderPass::describe 检查附件能力、颜色 aspect 和管线格式一致性。日志没有给出失败的是哪一个条件，也没有给出创建描述符。已找到两条能触发最后一项的路径。

| Metal 格式 | IOSurface 存储 | 可写附件 |
| --- | --- | --- |
| BGR10_XR | A2R10G10B10 | 原生打包，Compiler 和 RenderPass 处理编码及清屏 |
| BGR10_XR_sRGB (555) | A2R10G10B10 | RGBA16F |
| BGRA10_XR 和 BGRA10_XR_sRGB | RGBA16 UNORM | RGBA16F |

用法为零允许渲染。旧逻辑只检测显式写标志，另有从打包父纹理继承 _codes 的视图路径。两者都能把打包格式交给预期浮点格式的管线。现在可写表面和需要转换的视图按目标格式选择颜色副本，从原始平面解码、渲染、再编码。只读视图仍可共用编码数据。没有改动不支持渲染的视频格式、附件校验、Pipeline 的混合规则或 builtin_shaders.cc 的传递函数。Formats::twin 用于 Vulkan 同类视图，不能把 32 位打包图像直接解释成 64 位浮点图像。本次转换限于 IOSurface，未实现私有图像跨存储格式的视图转换。

## 故障地址与 IR3

- reports/ram-starts.md 的历史记录显示 GPU ID2 为 0x5511。Adreno740 0bd6c5e 从 UBS 取 5，得到 48 位输入。ArmSmmu4K caa70b0 用 64 减输入位数设置 T0SZ，即 16。36 位甚至容不下当前 512 GiB 页表范围。endFault 返回去掉格式位的 FSR、FAR 低字、高字和 FSYNR0，PongAdrenoCp 拼接两个完整的字。没有找到软件截成 36 位的步骤。0xe2780000 符号扩展至 48 位是 0xffffe2780000，与实测不同。
- GpuSpace::reserve 从 0x20000000 向上找空位，64 KiB 对齐且不跨 4 GiB 边界。两个地址均在范围内。GpuResidency 可先保留无物理页的地址，tu_knl_darwin 取内核 IOVA，memory.cc 的 util_vma_heap 只在已分配块内切分。CPU vmmap 和 wired 字节都不能给出 GPU 地址上界。ownerAt 在轮询时找不到对应连接才显示 nobody's，不能据此断言释放后访问。日志仅在累计 1、10、100、1000 等次数输出，不能证明每次 FAR 都相同。250 ms 是采样周期。
- ArgumentBuffer、Draws、Dispatches、IndirectCommands 和 shader_abi.h 区分 64 位缓冲地址和堆槽。commands.cc 分写地址低高字，record.cc 绑定描述符堆，heap.cc 扩容后 queue.cc 在提交时更新基址。没有从现有记录定位到具体指令、描述符、间接包或已释放对象。两个 FAR 与 2^36 的差值本身不能证明回绕。未改地址掩码、页表映射或回收策略。
- 固定 Mesa 410402205e4a54f6b596f30afbfa48903b2a574b 的 ir3_compiler.c 默认在 Gen 7 启用 has_alias_tex。ir3_alias.c 的两处检查均接受关闭该能力或 NOALIASTEX。板级启动参数转发仅在 m2v 插件。TurnipMetal 的 compiler/machine_code.cpp 与 backend/builtin_shaders.cc 分别调用 tu_compiler_init。补丁 0030 在共同的 IR3 初始化处只对 0x07030002 关闭该能力，不依赖进程环境。旧版 m2v 的马赛克经验不能证明这次故障由该指令引起。

## 2026-12-30 实机复测：GPS / Wi-Fi 定位与 `locationd` 反汇编结论

在小米平板 6 Pro（12 GB / 512 GB 天马屏，macOS 27.3 `26C5035r`，2026-12-30 04:33:21 UTC 构建，已包含 `vmm-hide` 中的 `locationd`）上通过 SSH 完成了只读实机抓包与 `/usr/libexec/locationd`（arm64e）反汇编验证：

### 1. 硬件 GPS 说明
- 本移植仓库未包含高通 GNSS / GPS 硬件驱动；原生 Mac 亦无 GPS 模块，macOS 定位完全依赖 `locationd` 扫描周边 Wi-Fi 热点（BSSID + RSSI）并向苹果定位服务器请求坐标。
- 实机 MobileGestalt 查询确认：`wifi = true`、`location-services = true`、`gps = false`、`DeviceClass = Mac`、`ProductType = Mac17,11`、`HWModelStr = K114cAP`、`WifiAddressData = <en0 MAC>`。

### 2. 反汇编证实：`IsVirtualDevice` 并非定位失败根因
- 在 `/usr/libexec/locationd` 中，`MGCopyAnswer(@"IsVirtualDevice")`（`0x10014e854`）仅被 `_CLDaemonGetLocationServicesCapable`（`0x1000289e8`）调用一次；当返回 `true` 时走的是 `"guest devices are always considered location services capable"`，即虚拟机反而会被直接视为支持定位能力。
- 因此，仅将 `locationd` 加入 `package/BootWatchdogPolicy.c` 的 `vmm-hide` 名单不足以恢复 Wi-Fi 定位。

### 3. 实机定位链路完整证据（含重启后抓取）
1. **权限与开关正常**：`/var/db/locationd/Library/Preferences/ByHost/com.apple.locationd.*.plist` 中 `LocationServicesEnabled = true`，`CLLocationManager.locationServicesEnabled()` 返回 `true`，Weather 授权为 `AuthorizedAlways`。
2. **`CLWifiLocationProvider` 正常启用**：通过临时开启 `com.apple.locationd.Position` 调试日志确认，重启前快照显示 `WifiOff=0`、`NoReach=0`、`Unassociated=0`、`name,wifi,active,1`、`WifiLoc, desiredAccuracy, 100.0`。
3. **Wi-Fi 硬件扫描与 `locationd` 主动扫描均正常**：
   - 使用 `CoreWLAN`（`CWWiFiClient.interface().scanForNetworks(withSSID: nil)`）实测可立即扫到周边 5 个 Wi-Fi 热点。
   - 重启后 `04:37:15.045 PST`（开机 174 s），`airportd` 收到 `locationd`（pid 149）发出的 live 扫描请求（`scanType=1`，`channelSubsetCount=13`，覆盖 2.4 GHz 1–13 信道），`04:37:15.519` 完成（耗时 `0.463 s`，`error=0`），**返回 `scanResultsCount=8`**。核对 `package/WifiScanResult.h`，扫描记录的时间戳、RSSI、信道与 BSSID 字段均正常。
4. **卡点在苹果定位服务端交互后的退避**：
   - 扫描完成拿到 8 个 AP 后，`mDNSResponder` 记录 `locationd` 在 `04:37:16.907` 与 `04:37:18.759` 两次解析苹果定位服务域名发起请求，但未能获得有效坐标，随后停止继续发起 Wi-Fi 扫描（此后每分钟仅向 `airportd` 查询 `GET POWER = 1` 与 `GET BSSID`）。
   - 进入退避后，所有定位客户端（`Weather`、`WeatherWidget`、`routined`、`analyticsagent`、`Maps`）在调用 `startUpdatingLocation` 后 **4–9 ms 内即收到本机快速失败**（`locationManager:didFailWithError:` / `location unavailable`，`Maps` 最终报 `MKLocationErrorDomain Code=5`）。
   - 该现象与上文 0.1.8-clozya 记录的苹果定位接口返回 **HTTP 400** 吻合：当前环境下（macOS 27.3 beta `26C5035r`、`Mac17,11`、无 SEP/BAA 硬件证明），驱动侧的 Wi-Fi 扫描链路已通，但服务端请求未能返回有效定位结果。当前「天气」需手动添加固定城市使用。

## 系统级定位兜底（待实机验证）

默认启用。启动、有效配置变化或收到 SIGHUP 时，守护进程先停止并清空模拟，再探测真实定位。成功后保留真实定位，每 30 分钟复查。报错或 8 秒内没有有效坐标时，立即请求 `locationd` 模拟北京（北纬 39.9042°、东经 116.4074°，水平精度 100 米，海拔 43.5 米，垂直精度 10 米）。每 60 秒刷新时间戳并检查模拟状态，期间不主动停用模拟探测。网络恢复后可手动重载以重试。

模拟位置可能影响天气、地图、自动时区等所有获准定位的客户端。配置文件不存在或未指定 `Enabled` 时默认启用。文件读取或解析失败、开关类型错误时禁用。系统缺少所需的模拟接口时不发送模拟请求。

以下命令仅适用于已安装该守护进程的平板 macOS。拉取源码不会安装或启用服务。

```sh
# 关闭并清空模拟
sudo defaults write /Library/Preferences/org.unixnu.location-fallback Enabled -bool false
# 重新开启并探测
sudo defaults write /Library/Preferences/org.unixnu.location-fallback Enabled -bool true
# 立即重读配置并按当前开关执行
sudo launchctl kill SIGHUP system/org.unixnu.location-fallback
```

系统配置文件为 `/Library/Preferences/org.unixnu.location-fallback.plist`。数值键用 `defaults write` 的 `-float` 写入。支持 `Latitude`（−90 到 90）、`Longitude`（−180 到 180）、`HorizontalAccuracy`（正数，米）、`ProbeTimeoutSeconds`（0.1 到 3600）和 `RefreshIntervalSeconds`（1 到 86400）。缺失或无效的数值分别回退到上述默认值。禁用时进程仍监听配置，SIGTERM 或 SIGINT 退出前清理模拟。

## 下一次获准的实机验证

1. 同步更新内核和 TurnipMetal.bundle（包括编译器与内置着色器）。先验证构建产物，再按仓库规定单独授权临时启动并登记。运行 surface.drawing-an-extended-range，检查四种 XR 的清屏、加载、混合和表面回读。
2. 手选同一城市，检查云层透明区、桌面模糊和小组件，单独运行 `arithmetic.halves-beside-zero`。定位另行验收。
3. 同一网络上分别测试 Weather 和自动时区，记录实际坐标回调、错误码、请求时间、扫描信道及新鲜 BSSID 数。可对照仅去掉 locationd 的版本。若仍失败，核对 IsVirtualDevice 的真实返回和定位服务响应。
4. 记录空闲、前台动画、后台暂停、重开各阶段的作业、故障增量、555 拒绝和 VFX 重启。只在必要时对照保留 XR 修复、撤去 0030 的构建，分离两项影响。
5. 若故障持续，采集 LIUQIN ADRENO 的 IAS/FSR/FAR/FSYNR0 及同一故障的 peak client end。后者为共享地址空间所有普通 reserve 的历史最大排他末端。FAR 大于等于该值时，可排除曾经分配给普通客户端的区间本身，仍可能是越界偏移。低于它不能证明曾分配。下一步按读写方向与出错队列关联提交记录、描述符和资源生命周期。
