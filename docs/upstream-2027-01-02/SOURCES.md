# 公开项目扫描清单

[结论](README.md) · [任务](TASKS.md) · [验证与冲突](EVIDENCE.md)

## 范围与读法

下方专表列出直接上游、额外组件和 Linux 设备树，后四张表列出 147 个补充仓库。链接固定到当时读取的提交，方便后来核对。

- [UniXNU 设备注册表](https://github.com/UniXNU/UniXNU/blob/c2ed8a2608a9b2e791ea040fd1b7252d08bdba2c/devices.toml) 有 563 条记录。按 `soc` 精确筛出 39 个 SM8475 和 5 个 SM8450 项目。再按 liuqin、SM8475、SM8450、Adreno 730、UniXNU、macOS、仓库名与 fork 关系补充。每条 GitHub 搜索最多取前 100 项，不声称穷尽所有项目。
- 合计 147 个不同仓库，143 个取得默认分支提交记录，按头提交去重为 127 组。116 份 README、65 份 board.toml 和 39 份递归路径清单用于初筛。上游 forks 接口返回 23 个仓库、16 个不同的默认分支头提交。数字彼此有交集。
- 表中“日志”取默认分支最近最多 12 条提交，“说明”和“配置”表示取得对应文件，“目录”表示查过 Git 路径树，“差分”表示另取分支或 PR 作 Git 对照。取得材料不代表逐行审查。筛选出的具体代码与取舍在[任务表](TASKS.md)和[验证记录](EVIDENCE.md)。
- 分类优先按注册表，再列其余直接 fork 和关键词候选。未登记、名称相近、旧分支、跨系统或不同芯片的条目均不能单凭名称确认硬件一致。404 仅保留注册表索引，未将其列作实现依据。

## 单独核对的来源

| 来源 | 快照 | 用途 |
|---|---|---|
| ClozyA/xiaomi-pad-6pro-2-macos | `15ad2c0308ab673b8c2cbd8a0e9e732e5f9da7e5` | [扫描基线 0.4.3-pre.1](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/tree/15ad2c0308ab673b8c2cbd8a0e9e732e5f9da7e5)，仓库中的标签指向此提交 |
| ClozyA/xiaomi-pad-6pro-2-macos | [6f6aaf5cf](https://github.com/ClozyA/xiaomi-pad-6pro-2-macos/tree/6f6aaf5cf9829a3a0cd9dc30102ac8b402b83473) | 首轮开发基线。后续 `ec5f197`、`0dad0cf`、`15ad2c0` 已复核 |
| fangjiejiee/xiaomi-pad-6pro-2-macos | [2ec505949](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/2ec505949dfed30f1fa25d70a49c3917c6371324) | 直接上游，含 #58、#59、#61。[发布标签到主线的差异](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/compare/521019d6c244082653b61a24c4ecaab3224fbc78...2ec505949dfed30f1fa25d70a49c3917c6371324) |
| [手写笔 #60](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/60) | [2c3110458](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/2c31104583608d883c05b6d948ee9406be44145f) | 以 `2ec5059` 为基线的 39 个文件，未计入主线 |
| [外屏、菜单栏和无线 #62](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/pull/62) | [cb91d3f68](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos/tree/cb91d3f68b501763348f5dd75512ff3baa964385) | 以 `2ec5059` 为基线的 12 个文件，未计入主线 |
| yzddmr6/TurnipMetal | [0ed185c6b](https://github.com/yzddmr6/TurnipMetal/tree/0ed185c6b13607e8f5697b3bb485465b33c7b031) | 1.3.0，查采样位置、提交顺序与采样器缓存 |
| UniXNU/QcomIris | [3944d5943](https://github.com/UniXNU/QcomIris/tree/3944d594347d39c4723e6fb41ac37018483e13e5) | 直接上游固定版本，已跑视频主机模型 |
| UniXNU/QcomIris | [9ed2ac783](https://github.com/UniXNU/QcomIris/tree/9ed2ac78370515933e6161708ec6b42bc13201d2) | 合入 VPU2 的主线，检查原设备补丁 |
| UniXNU/uefi-sheng | [f8cd5789f](https://github.com/UniXNU/uefi-sheng/tree/f8cd5789f33614fabee0901fbb512b050efbaa58) | 与构建脚本的固定值相同 |
| UniXNU/GopFramebuffer | [53f49cd50](https://github.com/UniXNU/GopFramebuffer/tree/53f49cd506aa8e07adcfda22a620a2c70671e5b6) | 本地所用底本，复测面板补丁顺序 |
| yzddmr6/linux-sm8450-liuqin | [ed0dad5d2](https://github.com/yzddmr6/linux-sm8450-liuqin/tree/ed0dad5d20d01abae222372e5c9981069311f22f) | liuqin 设备树及两级包含关系 |
| gregkh/linux | [458c6079f](https://github.com/gregkh/linux/tree/458c6079fc1d41d564c37679c8ace02cd83ee817) | 本项目 Wi-Fi 所用内核版本，独立比对 sm8450.dtsi |

## 同 SoC，SM8475（39）

| 仓库 | 注册板名或关系 | 读取提交 | 初筛材料 |
|---|---|---|---|
| `1696108518/UniXNU-liuqin` | liuqin | [907b8e91c](https://github.com/1696108518/UniXNU-liuqin/tree/907b8e91c88e71f698292abfd8db49ba90492dc4) | 日志 |
| `AFRIOR/UniXNU-liuqin` | liuqin · ipados | [3aba6bf7b](https://github.com/AFRIOR/UniXNU-liuqin/tree/3aba6bf7b651dbf9b7fb05baee92e0e0d30d9c16) | 日志、说明、配置 |
| `AGXMX666/UniXNU-pong` | pong · ipados | [ffdad781c](https://github.com/AGXMX666/UniXNU-pong/tree/ffdad781cb16b42a1fb5c984f77998253b821d8c) | 日志、说明、配置 |
| `Axiang-dev/UniXNU-rmx3551` | rmx3551 · ipados | [de4d4e155](https://github.com/Axiang-dev/UniXNU-rmx3551/tree/de4d4e1557eef3e16fe1f70cfec641979131f440) | 日志、说明、配置 |
| `Chengdong-Yu/UniXNU-pong` | pong · macos | [ee0038f96](https://github.com/Chengdong-Yu/UniXNU-pong/tree/ee0038f967c3ac83ebe11e7ee1d5511938a2f635) | 日志、说明、配置、目录 |
| `Dimerry/UniXNU-liuqin` | liuqin · fork · macos | [70a2a681c](https://github.com/Dimerry/UniXNU-liuqin/tree/70a2a681c037ead1dd9799c57415874082efdf19) | 日志、配置、目录、差分 |
| `Emilelu/UniXNU-mondrian` | mondrian · ios | [dbef68d61](https://github.com/Emilelu/UniXNU-mondrian/tree/dbef68d61974ff5e39310f653d148679b9d67fda) | 日志、说明、配置、目录 |
| `Jones119/UniXNU-yudi` | yudi · ipados | 未取得 | HTTP 404 |
| `LuoRogers/UniXNU-unicorn` | unicorn · ipados | [c5c7f491e](https://github.com/LuoRogers/UniXNU-unicorn/tree/c5c7f491e2c91809b9a418a70390f4dd748133c8) | 日志、说明、配置 |
| `QDYNPC/pd2301-unixnu` | pd2301 · ipados | [247befac1](https://github.com/QDYNPC/pd2301-unixnu/tree/247befac1642138e231ff61b2f0f4f30cae11fe8) | 日志、说明、配置 |
| `SFZ97/UniXNU-thor` | thor · ipados | [e9c7f81a3](https://github.com/SFZ97/UniXNU-thor/tree/e9c7f81a38dbca2a1ceba89ad38895d74d8ba5a9) | 日志、说明、配置 |
| `Shadowjavis/UniXNU-liuqin` | liuqin · ipados | [bb5527046](https://github.com/Shadowjavis/UniXNU-liuqin/tree/bb5527046b74f372425c60eade9c34a5bc8adc82) | 日志、说明、配置 |
| `TunJinshou050608/UniXNU-liuqin` | liuqin · macos | [6915c3b6d](https://github.com/TunJinshou050608/UniXNU-liuqin/tree/6915c3b6d6a84fa9611a6ee4758695428ef14663) | 日志、说明、配置 |
| `UniXNU/liuqin-ipados27-build` | liuqin · ipados | [3fc4e680d](https://github.com/UniXNU/liuqin-ipados27-build/tree/3fc4e680d070971d4ebd4f44f7504308bb4036d9) | 日志、说明、配置、目录 |
| `XTOM0706/UniXNU-mondrian` | mondrian · ipados | [9d1a14f83](https://github.com/XTOM0706/UniXNU-mondrian/tree/9d1a14f83d1050a042313f30dc9d5b7e80d31f7a) | 日志、说明、配置 |
| `Y3d4/UniXNU-pong-clean` | pong | [b2a9db757](https://github.com/Y3d4/UniXNU-pong-clean/tree/b2a9db7571bba44da3643a3dc8d21a4a8ed65476) | 日志、说明、配置 |
| `ZxbMsl160918/UniXNU-mondrian` | mondrian · ipados | [c39ff292e](https://github.com/ZxbMsl160918/UniXNU-mondrian/tree/c39ff292eee2726c0135f3ba3a98462c9c21d8de) | 日志、说明、配置 |
| `chsjvqhcb/Redmi-K50-Ultra` | diting · ipados | [01fcef749](https://github.com/chsjvqhcb/Redmi-K50-Ultra/tree/01fcef749291db7d651c58fc27891c1d0cfff829) | 日志、说明、配置 |
| `dddqmmx/UniXNU-diting` | diting · ios | [54b7cd546](https://github.com/dddqmmx/UniXNU-diting/tree/54b7cd546edd1124323e92cfff363812d05beaa9) | 日志、说明、配置 |
| `document97/UniXNU-liuqin` | liuqin · ipados | 未取得 | HTTP 404 |
| `epiloguess/UniXNU-asphalt` | asphalt · macos | [0ecf7e695](https://github.com/epiloguess/UniXNU-asphalt/tree/0ecf7e6953a3e8e4fe55dcae125c32e22b8d60d0) | 日志、说明、配置 |
| `hh233z/UniXNU-diting` | diting · ipados | [a16c5054b](https://github.com/hh233z/UniXNU-diting/tree/a16c5054bdf9877facf6596158dded26197dd839) | 日志、说明、配置 |
| `hhyygg2009/UniXNU-liuqin` | liuqin | [248ac9957](https://github.com/hhyygg2009/UniXNU-liuqin/tree/248ac99570c4c9f4540594fefbbf8147336245ae) | 日志、说明、配置 |
| `hxzbaka/UniXNU-pong` | pong | [b3526408e](https://github.com/hxzbaka/UniXNU-pong/tree/b3526408e35aa74fcc68747f557eb79766b20af0) | 日志、说明、配置 |
| `jcs66/UniXNU-liuqin-ipados27` | liuqin · ipados | [45f47b1e4](https://github.com/jcs66/UniXNU-liuqin-ipados27/tree/45f47b1e4c54407aca71f92082aa0e6c43f1de57) | 日志、说明、配置、目录 |
| `lwhhz/UniXNU-mondrian` | mondrian · ios | [d45255cb7](https://github.com/lwhhz/UniXNU-mondrian/tree/d45255cb7d1531e26263ef132f99fe7ec3337aa6) | 日志、说明、配置 |
| `menglilongxia/UniXNU-liuqin-ipados27` | liuqin · ipados | [86d5aee95](https://github.com/menglilongxia/UniXNU-liuqin-ipados27/tree/86d5aee951693fc8a873a618b8d608875b4d9bf0) | 日志、说明、配置、目录 |
| `mzyxsl/UniXNU-mondrian` | mondrian · ipados | [76552b884](https://github.com/mzyxsl/UniXNU-mondrian/tree/76552b88441757defce4080a241c2f0ea7464538) | 日志、说明、配置、目录 |
| `nagatoquin33/UniXNU-diting` | diting · ipados | [8451e9de6](https://github.com/nagatoquin33/UniXNU-diting/tree/8451e9de61c5eb6144bcb888609bff5a5efc34d6) | 日志、说明、配置 |
| `oooo1011/y700-gen2-macos` | asphalt · macos | [e73100a0e](https://github.com/oooo1011/y700-gen2-macos/tree/e73100a0e964b83ac52758fed451114c1d760540) | 日志、说明、配置、目录 |
| `qcater/unixnu-pgp110` | pgp110 · ipados | [3d52ed8de](https://github.com/qcater/unixnu-pgp110/tree/3d52ed8de6c12226bf297d02ab5c2296f487ef71) | 日志、说明、配置 |
| `qiumochen/UniXNU-zizhan` | zizhan · ipados | [b714c59da](https://github.com/qiumochen/UniXNU-zizhan/tree/b714c59da14e21543d8ef554722a4b6625d644ea) | 日志、说明、配置 |
| `rsarigul15-commits/UniXNU-mondrian` | mondrian · ipados | [89a6d0a2a](https://github.com/rsarigul15-commits/UniXNU-mondrian/tree/89a6d0a2a357753cc31f5c2e6618c18ac1f70c30) | 日志、说明、配置 |
| `takasugl/UniXNU-udon` | udon | [ad550a97f](https://github.com/takasugl/UniXNU-udon/tree/ad550a97f612836181dd36c6c08b1d7e90fb7b14) | 日志、说明、配置 |
| `wang2857/UniXNU-diting` | diting · ipados | [76abfbe94](https://github.com/wang2857/UniXNU-diting/tree/76abfbe9486bfe83aecbe8d0b74ba8dc212b8393) | 日志、说明、配置 |
| `wanweiyang/UniXNU-gem` | gem · macos | [6ede3d750](https://github.com/wanweiyang/UniXNU-gem/tree/6ede3d75012656d8c9d6a45d39f9162a820cfd4d) | 日志、说明、配置 |
| `wohusaixing/UniXNU-mondrian` | mondrian · ipados | 未取得 | HTTP 404 |
| `xz1c/UniXNU-pong` | pong · ipados | [ad5f7a042](https://github.com/xz1c/UniXNU-pong/tree/ad5f7a04288c2b154a28fb064b952233e6472719) | 日志、说明、配置 |
| `zhouzhoublm/UniXNU-unicorn` | unicorn · ipados | 未取得 | HTTP 404 |

## 同 GPU 参考，SM8450（5）

| 仓库 | 注册板名或关系 | 读取提交 | 初筛材料 |
|---|---|---|---|
| `Jakjjeong/UniXNU-gts8wifi` | gts8wifi · ipados | [61fc5800a](https://github.com/Jakjjeong/UniXNU-gts8wifi/tree/61fc5800ab343ad02a863445f16d7fd04456113b) | 日志、说明、配置、目录 |
| `amethyst8118/UniXNU-zeus` | zeus · ios | [adb487cd0](https://github.com/amethyst8118/UniXNU-zeus/tree/adb487cd09f6afd5d80fd693c2dccb110636f0c6) | 日志、说明、配置、目录 |
| `lengcece/UniXNU-cupid` | cupid · ios | [2a8672888](https://github.com/lengcece/UniXNU-cupid/tree/2a8672888ee79b5460b73eac652aa642f925f9bf) | 日志、说明、配置 |
| `obaosp/UniXNU-cupid` | cupid · ios | [c95436902](https://github.com/obaosp/UniXNU-cupid/tree/c954369020ef95a8cb6239c65c9be4e42bb86de7) | 日志、说明、配置 |
| `pawlickerr/UniXNU-negroni` | negroni | [f812002ae](https://github.com/pawlickerr/UniXNU-negroni/tree/f812002ae3e6b861d23007efdfd9f1c394934ba9) | 日志、说明、配置 |

## 其余直接 fork（22）

| 仓库 | 注册板名或关系 | 读取提交 | 初筛材料 |
|---|---|---|---|
| `1827529960/xiaomi-pad-6pro-2-macos` | fork | [1eb27ecc3](https://github.com/1827529960/xiaomi-pad-6pro-2-macos/tree/1eb27ecc39a31f2f5d5e62aa64accd8574aad47e) | 日志 |
| `Cocoeasy/xiaomi-pad-6pro-2-macos` | fork | [2fb677b86](https://github.com/Cocoeasy/xiaomi-pad-6pro-2-macos/tree/2fb677b86f3b596c5c1e29800a3d9e881b9ea33f) | 日志、差分 |
| `Cookiesnob/xiaomi-pad-6pro-2-macos` | fork | [21513f916](https://github.com/Cookiesnob/xiaomi-pad-6pro-2-macos/tree/21513f916333f6a1feddbf3757500447907b264b) | 日志 |
| `DaheFuture/xiaomi-pad-6pro-2-macos` | fork | [720a4b81d](https://github.com/DaheFuture/xiaomi-pad-6pro-2-macos/tree/720a4b81dabc09d859c2d8d6403fa67fcc948d87) | 日志 |
| `Dopmine7/xiaomi-pad-6pro-2-macos` | fork | [e041846f7](https://github.com/Dopmine7/xiaomi-pad-6pro-2-macos/tree/e041846f7b754de7a9378eeec1729ea551366d94) | 日志、差分 |
| `Groovestar/xiaomi-pad-6pro-2-macos` | fork | [21513f916](https://github.com/Groovestar/xiaomi-pad-6pro-2-macos/tree/21513f916333f6a1feddbf3757500447907b264b) | 日志 |
| `MP2333/xiaomi-pad-6pro-2-macos` | fork | [521019d6c](https://github.com/MP2333/xiaomi-pad-6pro-2-macos/tree/521019d6c244082653b61a24c4ecaab3224fbc78) | 日志 |
| `SakuraZero2077/xiaomi-pad-6pro-2-macos` | fork | [5a7da406f](https://github.com/SakuraZero2077/xiaomi-pad-6pro-2-macos/tree/5a7da406f7c0747926a9d34df934fda47279b25e) | 日志 |
| `Wuhaoze233/xiaomi-pad-6pro-2-macos` | fork | [521019d6c](https://github.com/Wuhaoze233/xiaomi-pad-6pro-2-macos/tree/521019d6c244082653b61a24c4ecaab3224fbc78) | 日志、差分 |
| `Zachary6613/xiaomi-pad-6pro-2-macos` | fork | [521019d6c](https://github.com/Zachary6613/xiaomi-pad-6pro-2-macos/tree/521019d6c244082653b61a24c4ecaab3224fbc78) | 日志 |
| `abc167661/xiaomi-pad-6pro-2-macos` | fork | [14c21ad3c](https://github.com/abc167661/xiaomi-pad-6pro-2-macos/tree/14c21ad3c621b271e7d785539e4da95fa24f2f58) | 日志 |
| `goog729le-lang/xiaomi-pad-6pro-2-macos` | fork | [f0cc51adf](https://github.com/goog729le-lang/xiaomi-pad-6pro-2-macos/tree/f0cc51adf80bca60624cd3bc4a37c3a00c65fa00) | 日志 |
| `libai56/xiaomi-pad-6pro-2-macos` | fork | [496a79901](https://github.com/libai56/xiaomi-pad-6pro-2-macos/tree/496a79901fbd3462a05662820e9555a3e3a862d7) | 日志、目录、差分 |
| `lyc81944-pixel/xiaomi-pad-6pro-2-macos` | fork | [61cdf1550](https://github.com/lyc81944-pixel/xiaomi-pad-6pro-2-macos/tree/61cdf1550d41ff0d6948027a8e78342b5a6abc32) | 日志、差分 |
| `nathanatgit/xiaomi-pad-6pro-2-macos` | fork | [21513f916](https://github.com/nathanatgit/xiaomi-pad-6pro-2-macos/tree/21513f916333f6a1feddbf3757500447907b264b) | 日志 |
| `oaly69/xiaomi-pad-6pro-2-macos` | fork | [05ab8364b](https://github.com/oaly69/xiaomi-pad-6pro-2-macos/tree/05ab8364bb6979040ca159a7691a021a65d2e962) | 日志、目录、差分 |
| `paigugaijiao/xiaomi-pad-6pro-2-macos` | fork | [1f6a0d441](https://github.com/paigugaijiao/xiaomi-pad-6pro-2-macos/tree/1f6a0d4417669e1ad194350f8dfa59c4e42b0d65) | 日志、目录、差分 |
| `qyxxw998/xiaomi-pad-6pro-2-macos` | fork | [b64085843](https://github.com/qyxxw998/xiaomi-pad-6pro-2-macos/tree/b640858437cbc5bc5ee0ec38fbe0b2d5af3f5f0e) | 日志 |
| `reckless-huang/xiaomi-pad-6pro-2-macos` | fork | [21513f916](https://github.com/reckless-huang/xiaomi-pad-6pro-2-macos/tree/21513f916333f6a1feddbf3757500447907b264b) | 日志 |
| `telling890/xiaomi-pad-6pro-2-macos` | fork | [d51c107c1](https://github.com/telling890/xiaomi-pad-6pro-2-macos/tree/d51c107c16dc8278d7a3c838b8062084a268e4fb) | 日志 |
| `xuxw1688/xiaomi-pad-6pro-2-macos` | fork | [d51c107c1](https://github.com/xuxw1688/xiaomi-pad-6pro-2-macos/tree/d51c107c16dc8278d7a3c838b8062084a268e4fb) | 日志 |
| `zhouxinglin5201314-ui/xiaomi-pad-6pro-2-macos` | fork | [21513f916](https://github.com/zhouxinglin5201314-ui/xiaomi-pad-6pro-2-macos/tree/21513f916333f6a1feddbf3757500447907b264b) | 日志 |

## 补充候选与公共组件（81）

| 仓库 | 注册板名或关系 | 读取提交 | 初筛材料 |
|---|---|---|---|
| `ASGPIPO/xiaomi-pad6max-macos` | 搜索或依赖 | [4a88cb8c1](https://github.com/ASGPIPO/xiaomi-pad6max-macos/tree/4a88cb8c1ec3dbe708f73acf8bba72b98391c2d2) | 日志 |
| `Alodex1/xiaomi-pad6max-macos` | 搜索或依赖 | [e117faa5e](https://github.com/Alodex1/xiaomi-pad6max-macos/tree/e117faa5eec6b3533502538b786380306d9ee247) | 日志 |
| `ArthurAris/UniXNU-cupid` | 搜索或依赖 | [6b6cbedb4](https://github.com/ArthurAris/UniXNU-cupid/tree/6b6cbedb474ee9331847493584f94121cdf757e0) | 日志、说明、配置、目录 |
| `Chengdong-Yu-Bot/UniXNU-pong` | 搜索或依赖 | [3b0cf3ee4](https://github.com/Chengdong-Yu-Bot/UniXNU-pong/tree/3b0cf3ee4764cda6d01e69f30d1b78344b0994c5) | 日志、说明、配置 |
| `ClozyA/liuqin-MacOS` | 搜索或依赖 | [c58399b72](https://github.com/ClozyA/liuqin-MacOS/tree/c58399b7296577c1927d0ce23e5c88d6f9249955) | 日志、说明 |
| `Dopmine7/UniXNU-liuqin` | 搜索或依赖 | [d0fdf9215](https://github.com/Dopmine7/UniXNU-liuqin/tree/d0fdf9215e4187a919e265d2c23883fd32479f89) | 日志、说明 |
| `Emilelu/UniXNU-sm8475-common` | 搜索或依赖 | [85c4ea4e9](https://github.com/Emilelu/UniXNU-sm8475-common/tree/85c4ea4e94d1682c85ec26b4c0aba1c7abf81378) | 日志、说明、目录 |
| `Fly116/UniXNU-liuqin` | 搜索或依赖 | [c7d452c6b](https://github.com/Fly116/UniXNU-liuqin/tree/c7d452c6b3e61ea5ae6ddcb9f2fb5d8346807ca0) | 日志、说明、配置 |
| `Fly116/liuqin-macos27` | 搜索或依赖 | [06f693b15](https://github.com/Fly116/liuqin-macos27/tree/06f693b1555eafafec5781e8f11abe469ecfdcba) | 日志、配置 |
| `Hudson-SanMu/UniXNU-liuqin` | 搜索或依赖 | [c0d93bc96](https://github.com/Hudson-SanMu/UniXNU-liuqin/tree/c0d93bc96330d21faa54bdce6990ed503453f043) | 日志、说明 |
| `Joseph-qygo/UniXNU-asphalt` | 搜索或依赖 | [0ecf7e695](https://github.com/Joseph-qygo/UniXNU-asphalt/tree/0ecf7e6953a3e8e4fe55dcae125c32e22b8d60d0) | 日志、说明、配置 |
| `Joseph-qygo/UniXNU-sm8475-common` | 搜索或依赖 | [a8b37cd07](https://github.com/Joseph-qygo/UniXNU-sm8475-common/tree/a8b37cd07584dff256603d50f57f9ef043fd5fa3) | 日志、说明 |
| `Joseph-qygo/y700-macos-asphalt` | 搜索或依赖 | [e675d3fa1](https://github.com/Joseph-qygo/y700-macos-asphalt/tree/e675d3fa15233dae4444eef743b201ce8841d438) | 日志、说明 |
| `LOBO2874/xnu-liuqin-camera` | 搜索或依赖 | [448bb0334](https://github.com/LOBO2874/xnu-liuqin-camera/tree/448bb0334cced6ca4d41cec65d8449f6375b96d1) | 日志、说明、目录 |
| `LOBO2874/xnu-liuqin-mic` | 搜索或依赖 | [2b28d9fdc](https://github.com/LOBO2874/xnu-liuqin-mic/tree/2b28d9fdca618db681237fa9ff7e2393df383630) | 日志、说明、目录 |
| `LilLeapo/UniXNU-liuqin` | 搜索或依赖 | [0b64831a8](https://github.com/LilLeapo/UniXNU-liuqin/tree/0b64831a88a1e4de61384b731f07f14cf890e9aa) | 日志、说明、配置 |
| `Netfloating/UniXNU-cupid` | 搜索或依赖 | [ed9f7376e](https://github.com/Netfloating/UniXNU-cupid/tree/ed9f7376ec5ad02774a314033a15bbd28e5608c2) | 日志、说明、配置 |
| `QPRS-6/liuqin-MacOS` | 搜索或依赖 | [d84693339](https://github.com/QPRS-6/liuqin-MacOS/tree/d846933391d3b6ea440fec9950014525ac8115dd) | 日志、说明、目录 |
| `Rimikun/UniXNU-cupid` | 搜索或依赖 | [a4d7c1232](https://github.com/Rimikun/UniXNU-cupid/tree/a4d7c1232217d3e9652e692e63e6beb8a14aebdc) | 日志、说明、配置 |
| `SxhQWQ/UniXNU-pong` | 搜索或依赖 | [63d04bbf1](https://github.com/SxhQWQ/UniXNU-pong/tree/63d04bbf18dc89c8f1e21deb2df76ca3d55603ab) | 日志、说明、配置、目录 |
| `TunJinshou050608/UniXNU-sm8475-common` | 搜索或依赖 | [8777c7fdb](https://github.com/TunJinshou050608/UniXNU-sm8475-common/tree/8777c7fdb141bd66b671434f17f2f35ae591e636) | 日志、说明 |
| `UniXNU/Adreno740` | 搜索或依赖 | [9bf916094](https://github.com/UniXNU/Adreno740/tree/9bf9160945029173f2c64a688f8caed8d74927c5) | 日志、说明、目录 |
| `UniXNU/AdrenoMetal` | 搜索或依赖 | [a28c12ee2](https://github.com/UniXNU/AdrenoMetal/tree/a28c12ee2abee7ad6297c43f54a2629a6c3c33d1) | 日志、说明、目录 |
| `UniXNU/Ath12kWifi` | 搜索或依赖 | [247804bdb](https://github.com/UniXNU/Ath12kWifi/tree/247804bdb864f8ac7c7f3f105ed00954ebaae171) | 日志、说明、目录 |
| `UniXNU/QcaBluetooth` | 搜索或依赖 | [2e10ce0cb](https://github.com/UniXNU/QcaBluetooth/tree/2e10ce0cb3282d24ba511dc3ac11b9d108ec2073) | 日志、说明、目录 |
| `UniXNU/QcomDwc3` | 搜索或依赖 | [7a21e1b48](https://github.com/UniXNU/QcomDwc3/tree/7a21e1b48442ff8db3d055eef04764955649837f) | 日志、说明、目录 |
| `UniXNU/UniXNU` | 搜索或依赖 | [c2ed8a260](https://github.com/UniXNU/UniXNU/tree/c2ed8a2608a9b2e791ea040fd1b7252d08bdba2c) | 日志、说明、目录 |
| `UniXNU/UniXNU-sheng` | 搜索或依赖 | [d08f67e10](https://github.com/UniXNU/UniXNU-sheng/tree/d08f67e108e3a123ad42b42c308fbc417da20951) | 日志、说明、配置、目录 |
| `WangZhirong0316/liuqin-macos-build` | 搜索或依赖 | [1578734e5](https://github.com/WangZhirong0316/liuqin-macos-build/tree/1578734e5c8394dbe988eb550e6e630606a3b87e) | 日志、说明 |
| `Wuhaoze233/UniXNU-liuqin` | 搜索或依赖 | [c0d93bc96](https://github.com/Wuhaoze233/UniXNU-liuqin/tree/c0d93bc96330d21faa54bdce6990ed503453f043) | 日志、说明 |
| `XTOM0706/UniXNU-sm8475-common` | 搜索或依赖 | [d0c90f1e2](https://github.com/XTOM0706/UniXNU-sm8475-common/tree/d0c90f1e2f8d570b48030ec5062aef59d0040121) | 日志、说明 |
| `YouNiXNU/device_nothing_pong` | 搜索或依赖 | [ad43896fd](https://github.com/YouNiXNU/device_nothing_pong/tree/ad43896fd93d6fc492db19d719ea99b06bee6ad1) | 日志、说明、目录 |
| `YouNiXNU/sm8475_common` | 搜索或依赖 | [627f15d21](https://github.com/YouNiXNU/sm8475_common/tree/627f15d21d1e71c195ed4d5c265cd2899fa941b3) | 日志、说明、目录 |
| `a414339491-source/xiaomi-pad6max-macos` | 搜索或依赖 | [f2dabc938](https://github.com/a414339491-source/xiaomi-pad6max-macos/tree/f2dabc938c1951be24e3403f56cf9d240718706d) | 日志、说明、目录 |
| `a77710178a/UniXNU-sm8475-common` | 搜索或依赖 | [cd36e7097](https://github.com/a77710178a/UniXNU-sm8475-common/tree/cd36e709789940bb10479dd5e1b7420b54687992) | 日志、说明 |
| `andyli386/UniXNU-sm8475-common` | 搜索或依赖 | [c8ef69ab5](https://github.com/andyli386/UniXNU-sm8475-common/tree/c8ef69ab5d16ea5699bf1b1ca69edb49db753ef3) | 日志、说明 |
| `andyli386/pong-adreno` | 搜索或依赖 | [3e8ffa242](https://github.com/andyli386/pong-adreno/tree/3e8ffa2424e7915a1cc35da14b043057a87707e7) | 日志、说明 |
| `andyli386/pong-arm-cpu` | 搜索或依赖 | [ac65513a7](https://github.com/andyli386/pong-arm-cpu/tree/ac65513a780255a8b6771ae280068ef9586497d7) | 日志、说明 |
| `andyli386/pong-arm-dt-platform` | 搜索或依赖 | [09ecfcf62](https://github.com/andyli386/pong-arm-dt-platform/tree/09ecfcf62ea109c036500d8a1dbf88ef234831b8) | 日志、说明 |
| `andyli386/pong-metal` | 搜索或依赖 | [ccdbc294a](https://github.com/andyli386/pong-metal/tree/ccdbc294a9fa95b341fa6f926870ca07ddc663a4) | 日志、说明 |
| `andyli386/pong-power` | 搜索或依赖 | [c37179ed1](https://github.com/andyli386/pong-power/tree/c37179ed12ba7f981b2b088aea482b969085eb84) | 日志、说明 |
| `andyli386/pong-wifi` | 搜索或依赖 | [d2e33ca6e](https://github.com/andyli386/pong-wifi/tree/d2e33ca6e0f6a3b3e7881a45ab36c6920e7afb07) | 日志、说明 |
| `boomoodxf/UniXNU-liuqin` | 搜索或依赖 | [36b95b5c6](https://github.com/boomoodxf/UniXNU-liuqin/tree/36b95b5c60b83b728a17a96d77196acc0d1a82bf) | 日志、说明、配置 |
| `boyaoji16-ship-it/liuqin-csot-macos27-build` | 搜索或依赖 | [2c9531670](https://github.com/boyaoji16-ship-it/liuqin-csot-macos27-build/tree/2c953167025dd8e1580823cde5cc83e4794495ac) | 日志、说明 |
| `cc7w7cc/liuqin-MacOS` | 搜索或依赖 | [3a6a2ca9b](https://github.com/cc7w7cc/liuqin-MacOS/tree/3a6a2ca9bd257881985157884a83f8027521a1e6) | 日志、说明 |
| `ck66/UniXNU-asphalt` | 搜索或依赖 | [729a0abbe](https://github.com/ck66/UniXNU-asphalt/tree/729a0abbe4187131a60d9b33cab58272956a0874) | 日志、说明、配置 |
| `ck66/UniXNU-sm8475-common` | 搜索或依赖 | [a8b37cd07](https://github.com/ck66/UniXNU-sm8475-common/tree/a8b37cd07584dff256603d50f57f9ef043fd5fa3) | 日志、说明 |
| `clare-codex/UniXNU-asphalt` | 搜索或依赖 | [0ecf7e695](https://github.com/clare-codex/UniXNU-asphalt/tree/0ecf7e6953a3e8e4fe55dcae125c32e22b8d60d0) | 日志、说明、配置 |
| `du13518295603-sudo/liuqin-macos` | 搜索或依赖 | [f29e19b2c](https://github.com/du13518295603-sudo/liuqin-macos/tree/f29e19b2caf39fade5cec8bc09b9cb8ca27dcfaf) | 日志、说明 |
| `epiloguess/UniXNU-sm8475-common` | 搜索或依赖 | [a8b37cd07](https://github.com/epiloguess/UniXNU-sm8475-common/tree/a8b37cd07584dff256603d50f57f9ef043fd5fa3) | 日志、说明 |
| `fengyuany857-beep/xiaomi-pad-6pro-2-macos` | 搜索或依赖 | [324bad6f4](https://github.com/fengyuany857-beep/xiaomi-pad-6pro-2-macos/tree/324bad6f449089bc6404ffb058214cacd7e0870f) | 日志、说明、配置、目录、差分 |
| `hbbhwh-ui/liuqin-MacOS` | 搜索或依赖 | [2df904e2a](https://github.com/hbbhwh-ui/liuqin-MacOS/tree/2df904e2a0c5532a69dfb513855a860732d9333c) | 日志、说明 |
| `ikirenk/UniXNU-gts8pwifi` | 搜索或依赖 | [4f39877ac](https://github.com/ikirenk/UniXNU-gts8pwifi/tree/4f39877acd432495b8e6a92810e944ad34ec56b0) | 日志、说明、配置、目录 |
| `ioOvOoi/UniXNU-asphalt` | 搜索或依赖 | [0ecf7e695](https://github.com/ioOvOoi/UniXNU-asphalt/tree/0ecf7e6953a3e8e4fe55dcae125c32e22b8d60d0) | 日志、说明、配置 |
| `jackie099/nothing-phone-2-macos` | 搜索或依赖 | [7a49d8bd6](https://github.com/jackie099/nothing-phone-2-macos/tree/7a49d8bd6109902b71cce12ccf79da4d485b8c04) | 日志、说明、目录 |
| `kingsley2021/xiaomi-pad6max-macos` | 搜索或依赖 | [de89122f2](https://github.com/kingsley2021/xiaomi-pad6max-macos/tree/de89122f22c5517abe966ba1c78bec537ab6a8c8) | 日志、说明、目录 |
| `kkusala123/UniXNU-liuqin` | 搜索或依赖 | [6cc7a85fe](https://github.com/kkusala123/UniXNU-liuqin/tree/6cc7a85fef4ef319d8648e35542946111681e8cc) | 日志、说明、配置 |
| `laohuang12581/xiaomi-pad-6pro-2-macos-8g` | 搜索或依赖 | [bea8f7847](https://github.com/laohuang12581/xiaomi-pad-6pro-2-macos-8g/tree/bea8f78471628d0b5a0c8c43e3cbc06b95dc834a) | 日志、说明、配置 |
| `laomaoqiafan/UniXNU-liuqin` | 搜索或依赖 | [62d5734ea](https://github.com/laomaoqiafan/UniXNU-liuqin/tree/62d5734ea3c3b492194540fde2084a30363b15ea) | 日志、说明、配置 |
| `laomaoqiafan/liuqin-macos27-ci` | 搜索或依赖 | [e1ed672cb](https://github.com/laomaoqiafan/liuqin-macos27-ci/tree/e1ed672cb6ec680aae7c11ea62f5ae0cc68803ea) | 日志、说明、配置 |
| `lijay559/UniXNU-liuqin` | 搜索或依赖 | [66b09ad3f](https://github.com/lijay559/UniXNU-liuqin/tree/66b09ad3f76aa1308eccd9aa78b25fbda86e292b) | 日志、说明、配置 |
| `linqu-biny/UniXNU-liuqin` | 搜索或依赖 | [6b5b97ec6](https://github.com/linqu-biny/UniXNU-liuqin/tree/6b5b97ec6de96930066f36a1bd7ef514ff5b865f) | 日志、说明 |
| `louisgoodabxd/UniXNU-cupid` | 搜索或依赖 | [0f06194eb](https://github.com/louisgoodabxd/UniXNU-cupid/tree/0f06194eb7fb2ca3f0a60a95e2222abb4a4408ff) | 日志、说明、配置 |
| `lukamorefree/y700-macos-asphalt` | 搜索或依赖 | [3477c3265](https://github.com/lukamorefree/y700-macos-asphalt/tree/3477c326586a1e19543bdc541876c4602071373d) | 日志、说明 |
| `lwhhz/UniXNU-sm8475-common` | 搜索或依赖 | [2b5eb4d24](https://github.com/lwhhz/UniXNU-sm8475-common/tree/2b5eb4d24fe64197c7c90a2a0cac8a8ef27ad3b5) | 日志、说明 |
| `menglilongxia/xiaomi-pad-6pro-macos-turbo` | 搜索或依赖 | [e61e8c415](https://github.com/menglilongxia/xiaomi-pad-6pro-macos-turbo/tree/e61e8c415f9432359c6e0ee12c638947927f9655) | 日志、说明、配置、目录、差分 |
| `minsaiwaka/liuqin-camera-macos` | 搜索或依赖 | [47d03706b](https://github.com/minsaiwaka/liuqin-camera-macos/tree/47d03706bcd1976dfe94475e1803fd7f92c651ca) | 日志、说明 |
| `paijipao123/y700-macos-asphalt` | 搜索或依赖 | [ebe8b5714](https://github.com/paijipao123/y700-macos-asphalt/tree/ebe8b57143137c7e1784d47ee8855ea6129f22bd) | 日志、说明 |
| `qasg/liuqin-MacOS` | 搜索或依赖 | [c58399b72](https://github.com/qasg/liuqin-MacOS/tree/c58399b7296577c1927d0ce23e5c88d6f9249955) | 日志、说明 |
| `qwqaqwqaqwqaq/UniXNU-liuqin` | 搜索或依赖 | [203d70144](https://github.com/qwqaqwqaqwqaq/UniXNU-liuqin/tree/203d701448307f53c814cb4c923215a04ad65786) | 日志、说明、配置 |
| `v1-727/Sm8475Ufs` | 搜索或依赖 | [e545aa030](https://github.com/v1-727/Sm8475Ufs/tree/e545aa03034dfe3c514bb7c839d6e1b4dc14c44a) | 日志、说明、目录 |
| `verssionhack/UniXNU-liuqin` | 搜索或依赖 | [c0d93bc96](https://github.com/verssionhack/UniXNU-liuqin/tree/c0d93bc96330d21faa54bdce6990ed503453f043) | 日志、说明 |
| `wuhaoran956-cyber/UniXNU-liuqin` | 搜索或依赖 | [fb0ad9f61](https://github.com/wuhaoran956-cyber/UniXNU-liuqin/tree/fb0ad9f619dbad0ddb6c9997a6ab165efd47a603) | 日志、说明、配置、目录 |
| `wuhaoran956-cyber/liuqin-MacOS` | 搜索或依赖 | [907ebde8d](https://github.com/wuhaoran956-cyber/liuqin-MacOS/tree/907ebde8de183a84fd25328cdc8e94828914cea3) | 日志、说明、目录 |
| `xNekom/UniXNU-sm8475-common` | 搜索或依赖 | [c5b50c392](https://github.com/xNekom/UniXNU-sm8475-common/tree/c5b50c3927a5f29c8054e3b851448eb57812f51c) | 日志、说明 |
| `xiaokang1993/xiaomi-pad6max-macos` | 搜索或依赖 | [2da9d36b2](https://github.com/xiaokang1993/xiaomi-pad6max-macos/tree/2da9d36b23f9dd214ef22a7a56d3513519f2cd3b) | 日志、说明 |
| `xuybear/xiaomi-pad6max-macos` | 搜索或依赖 | [cac755a95](https://github.com/xuybear/xiaomi-pad6max-macos/tree/cac755a950f71b1882b98eecc45915de871a8136) | 日志、说明 |
| `yexinggang/UniXNU-liuqin` | 搜索或依赖 | [ceee72ac0](https://github.com/yexinggang/UniXNU-liuqin/tree/ceee72ac0056a6623dc49adc8a030c262b78606c) | 日志、说明 |
| `yzddmr6/ErhaiStatus` | 搜索或依赖 | [2bab70238](https://github.com/yzddmr6/ErhaiStatus/tree/2bab70238471b98f573fef34a2274370bdc0d53a) | 日志、说明、目录 |
| `yzddmr6/onepluspad-2pro-macos` | 搜索或依赖 | [58fbb28c3](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/58fbb28c3de8e10b79753f79461ecf30169f9f17) | 日志、说明、目录 |
| `zyl845684086/UniXNU-asphalt` | 搜索或依赖 | [0ecf7e695](https://github.com/zyl845684086/UniXNU-asphalt/tree/0ecf7e6953a3e8e4fe55dcae125c32e22b8d60d0) | 日志、说明、配置 |
