# 天气定位与动画排查

依据是机主提供的 0.1.8-clozya 日志（26C5035r，gpu-turnip=1）。本次只做源码和主机验证，没有启动设备。

## 定位

Weather 已授权，locationd 与定位服务交换过数据。HTTP 400 能证明端点可达，不能证明定位请求有效或服务端返回了坐标。2–19 ms 失败符合本地快速失败，也可能是前一次失败后的退避。06:03:44 的三信道扫描说明并非从此完全停止扫描。

CLPlatformInfo 查询 IsVirtualDevice。原名单没有 locationd，现将它加入 macOS 的 vmm-hide。核心补丁以 proc_best_name 匹配，256 字节缓冲区含末尾零，新名单占 194 字节。其他进程读到 1 仍属预期。尚无证据证明 IsVirtualDevice 只取决于这个 sysctl，也未证实该分支拒绝定位。

### Wi-Fi 审核

- WifiNet.cpp 和 WifiScan.h 将类型 3 当作缓存查询。类型 2 仍受正常策略约束。请求 10 和 86 的信道表按 2.4/5 GHz 标记转 MHz、去重。1、6、11 对应 2412、2437、2462 MHz，并不涵盖附近所有 AP。
- WifiScanPolicy.h 在有历史结果时保护关联过程和入网后 15 秒。稳定连接下，20 秒内扫过全部所需信道可复用结果。省电条件下另有全局 60 秒限制，可能挡住不同信道的请求。扫描合并也不保证访问新增信道。缓存应答延迟约 2 秒，与本例 125 ms 不符。
- 结果按 BSS 遍历，超过 60000 ms 的跳过。WifiScanResult.h 用连续时钟纳秒减去 age_ms 换算的纳秒，时间戳位于 0x8d0。缓存计数本身不保证新鲜，不能把旧结果重打当前时间。6 个历史 BSS 不能推导出特定三信道应返回 6 个。
- LiuqinWifi 的常规 ath11k 参数由 scripts/build-liuqin-ath11k.py 修改，主动/被动驻留 30/105 ms，保守自适应。AWDL 使用独立参数。111 ms 和 442 ms 没有表明这两次扫描超时。未找到能解释本次单结果的确定性丢弃，保留无线策略。主机测试仅覆盖请求解析、信道、普通限流和年龄，不模拟固件、全局省电判断或定位服务。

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

## 下一次获准的实机验证

1. 同步更新内核和 TurnipMetal.bundle（包括编译器与内置着色器）。先验证构建产物，再按仓库规定单独授权临时启动并登记。运行 surface.drawing-an-extended-range，检查四种 XR 的清屏、加载、混合和表面回读。
2. 同一网络上分别测试 Weather 和自动时区，记录实际坐标回调、错误码、请求时间、扫描信道及新鲜 BSSID 数。可对照仅去掉 locationd 的版本。若仍失败，核对 IsVirtualDevice 的真实返回和定位服务响应。
3. 记录空闲、前台动画、后台暂停、重开各阶段的作业、故障增量、555 拒绝和 VFX 重启。只在必要时对照保留 XR 修复、撤去 0030 的构建，分离两项影响。
4. 若故障持续，采集 LIUQIN ADRENO 的 IAS/FSR/FAR/FSYNR0 及同一故障的 peak client end。后者为共享地址空间所有普通 reserve 的历史最大排他末端。FAR 大于等于该值时，可排除曾经分配给普通客户端的区间本身，仍可能是越界偏移。低于它不能证明曾分配。下一步按读写方向与出错队列关联提交记录、描述符和资源生命周期。
