# App Store 与 Apple 账户登录排查记录

本文档记录 2026-12-30 在小米平板 6 Pro（`liuqin`，12 GB / 512 GB 天马屏，macOS 27.3 `26C5035r`，`gpu-turnip=1`）上对 App Store 登录问题的源码核对与实机 SSH 排查结论。

## 1. 源码层面的登录前置条件

在 `0.2.0` 之前，系统源码中连续存在 3 项会直接阻断 Apple 账户 / App Store 登录的缺陷。如果平板仍停留在基于 `0.1.7` 或 `0.1.20` 的旧镜像，登录会在本机直接失败：

1. **FairPlay 本地密钥选择子 `0x899` / `0x89c`（`0.1.16` 起支持）**
   - `drivers/SoftwareAES/NativeAES.cpp` 需要支持 `0x899`（FairPlay 本地状态封装，用于 `/private/var/db/adi` 与 `/private/var/db/fpsd`）和 `0x89c`（FairPlay Streaming）。
   - 旧版驱动只支持 `0x8a4`，会导致 `fairplayd` 每 10 秒以 `status == -22` 崩溃退出，无法生成登录凭据。
2. **`en0` 内置主网卡标记与 `AppleIDSettings` 虚拟机隐藏（`0.1.17` 起支持）**
   - `package/ShengEthernet.cpp` 在 `ShengWifiInterface::markBuiltIn()` 中为 `en0` 写入 `IOBuiltin = true` 和 `IOPrimaryInterface = true`。
   - `package/BootWatchdogPolicy.c` 将 `AppleIDSettings` 加入 `vmm-hide` 列表，使其读取 `kern.hv_vmm_present` 时返回 `0`。
3. **设备树 `/chosen/mac-address-wifi0` 与独立芯片编号（`0.2.0` / `0.2.1` 起支持）**
   - `drivers/LiuqinWifi/LiuqinWifiPlatform.cpp` 的 `publishMacDT()` 在 macOS 下将 `en0` 地址写入 `/chosen/mac-address-wifi0`（供 MobileGestalt 的 `WifiAddressData` 读取）。缺失时，`InitializeAbsinthe` / `NACInit` 会在本机直接报 `-44006`（界面提示“无法联系服务器”）。
   - `package/WifiAddress.h` 与 `package/FairPlayIdentity.h` 要求 `/chosen/unique-chip-id` 为非 `0`、非 `1`（公开默认值 `SHENG_FP_DEFAULT_CHIP`）的独立设备号；否则内核不会派生 `serial-number` / `mlb-serial-number` / `unique-device-id`，Wi-Fi 也会退回共享 MAC `02:4c:51:10:00:01`。

## 2. 2026-12-30 实机排查环境与基线状态

实机运行 2026-12-30 04:33:21 UTC 构建的内核（macOS 27.3 `26C5035r`），通过 SSH 只读核验底层状态均正常：

- **设备树与身份**：`/chosen/unique-chip-id` 为独立非默认值；`/chosen/mac-address-wifi0` 与 `en0` MAC 地址一致，且为每机独立派生地址。
- **网卡属性**：`ShengWifiInterface` 上 `en0` 的 `IOBuiltin = Yes`、`IOPrimaryInterface = Yes`。
- **加密与隐藏计数**：`sysctl -n kern.unixnu_fairplay_diag` 显示 `aes_registered=1`、`fairplay_0x899_uses=1`、`fairplay_0x89c_uses=3`、`nonce_0x8a4_uses=5`、`unsupported_uses=0`、`vmm_hide_hits=2655`。
- **系统时间**：NTP 已同步，时钟准确。

## 3. 实机现象：App Store 直接入口失败与绕过成功链路

### 3.1 直接从 App Store 入口登录时的报错

尽管底层基线和「系统设置 → Apple 账户」均已正常，但在实机日志（2026-12-29 21:21–21:35 PST / 北京时间 2026-12-30 13:21–13:35）中，直接从 App Store 发起登录存在以下问题：

1. **App Store 相关进程不在 `vmm-hide` 名单中**
   - `board.toml` 默认设置 `vmm-present = 1`，仅 `package/BootWatchdogPolicy.c` 中 `vmm-hide` 列出的进程读取 `kern.hv_vmm_present` 为 `0`（内核缓冲区上限 255 字节，当前名单已占约 211 字节）。
   - `App Store`、`appstoreagent`、`amsaccountsd`、`commerce` 均不在名单内，读取 `kern.hv_vmm_present` 仍为 `1`。
2. **本地令牌缺失与 Anisette v1 失败**
   - 初次打开 App Store 时，`AMSMediaTokenServiceKeychainStore` 查询 Keychain 报 `Status: -25300`；`App Store` 的 `AMSURLRequestEncoder` 报 `Failed to add GUID parameters/header (AMSErrorDomain code=2)`。
   - `appstoreagent` 生成本地 Anisette v1 请求头时持续报错：
     ```text
     AMSAnisette: Failed to generate Anisette (type: 1) headers. error = -45061
     ```
3. **无 SEP 硬件导致的非阻断报错**
   - `amsaccountsd` 与 `appstoreagent` 在购买/认证评估阶段会记录 BAA/FDS 失败：
     - `com.apple.asd.ca Code=-707 "Error getting BAA certificate"`
     - `com.apple.MobileActivation.ErrorDomain Code=-25`
     - `CryptoTokenKit Code=-3, AKSError=-536870201`
   - 上述无 SEP 报错本身为非阻断（`akd` 日志明确标注 `Not blocking`）。

### 3.2 通过“打开游戏 → 登录”成功绕过的实机日志

机主随后通过打开游戏触发登录弹窗，成功完成 App Store 登录并正常下载安装应用（实测成功下载并安装 `/Applications/Xcode.app`）。对应日志时间线（PST）：

1. **`21:35:30`**：触发系统级 `AMSAuthenticateTask`（`AMSAuthenticateOptionsServiceType = 2`，`AMSAuthenticateOptionsPromptTitle = 需要登录`），请求转交由系统认证守护进程 `akd` 处理。
2. **`21:35:41 – 21:35:58`**：`akd`（位于 `vmm-hide` 名单内）弹出交互登录框（`AKAuthenticationError Code=-7012`）完成密码验证，生成 PET 凭据。
3. **`21:36:14 – 21:36:16`**：`amsaccountsd` 与 `appstoreagent` 绕过失败的 Anisette `type: 1`（`-45061`），回退至 Anisette `type: 2`（由 `akd` / `adid` 提供），完成认证并写入系统账户库：
   ```text
   AMSAuthenticateTask: Finish with verified account after successful authentication
   AMSFinanceAuthenticateResponse: Authentication finished (success: 1)
   ```
4. **结果验证**：
   - `~/Library/Accounts/Accounts4.sqlite` 中 `IDMS`、`Apple ID`、`iCloud` 与 **`iTunes Store`** 均落盘为 `ZACTIVE = 1, ZAUTHENTICATED = 1`。
   - `02:40 – 02:41 PST`（北京时间 18:40–18:41）：`/Applications/Xcode.app` 下载安装完成并正常上报 `songDownloadDone`。

## 4. 使用建议与实机自检命令

- **登录建议**：如遇到 App Store 左侧直接点“登录”反复失败，可先在「系统设置 → Apple 账户」登录，或通过打开游戏 / 点击任意应用下载触发系统级 `akd` 登录弹窗完成认证；账户凭据落盘后即可正常使用和下载。
- **终端自检命令**：
  ```sh
  # 1. 核对 /chosen 中的 Wi-Fi 地址与独立芯片号
  ioreg -p IODeviceTree -n chosen | grep -E "mac-address-wifi0|unique-chip-id"

  # 2. 核对 SoftwareAES 0x899/0x89c 与 vmm-hide 计数
  sysctl -n kern.unixnu_fairplay_diag

  # 3. 核对 en0 内置主网卡属性与系统时间
  ioreg -rc ShengWifiInterface | grep -E "IOBuiltin|IOPrimaryInterface|IOInterfaceName"
  date
  ```
