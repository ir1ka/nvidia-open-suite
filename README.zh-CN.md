# NVIDIA Open Suite 用户手册

[English](README.md) | **简体中文**

**发行版验证范围：Suite 打包与真实 DKMS 构建已在 Debian 13 和 Ubuntu 24.04 上按各自最新内核 headers 验证；Ubuntu 的 APT 事务会替换 `nvidia-dkms-open` 并保留 `nvidia-driver-open`。620.70.06 与 620.70.10 作为两个独立版本同时支持。full BAR1 的实机结果来自 620.70.06 构建（A100 主机）；620.70.10 是上游补丁级更新，补丁集相同，但尚未在该主机上重跑。

集成 NVIDIA open 驱动的 CMP 解锁与 PCIe P2P。项目统一在 `main` 维护，使用 Suite 自有版本号（当前 **2.2.0**），未来发行标签采用 `v<Suite版本>`。历史驱动基线分支及标签保留为归档，不再作为并行开发分支。

## 支持的 NVIDIA open 版本

机器可读白名单为 [`supported-drivers.json`](supported-drivers.json)。仅允许列表中存在、且具有匹配的已审阅补丁和源码配置的版本准备源码和构建 deb；自动检测及显式 `--driver-version` 均执行检查，本地源码或离线归档也不能绕过。

| NVIDIA open 版本 | Suite 版本 | 状态 | 发行版验证 |
| --- | --- | --- | --- |
| 610.43.02 | 2.2.0 | 支持；RTX 30/40 动态小 BAR1 仍为预览 | 仅 Debian 13 |
| 620.70.06 | 2.2.0 | 支持；仅 full 与 dynamic BAR1（CMP 解锁仍限 610.43.02） | Debian 13 与 Ubuntu 24.04 打包及真实 DKMS 构建；Ubuntu 24.04 提供者替换及 A100 full BAR1 实机 |
| 620.70.10 | 2.2.0 | 支持；仅 full 与 dynamic BAR1（CMP 解锁仍限 610.43.02） | Debian 13 与 Ubuntu 24.04 打包及真实 DKMS 构建；上游补丁级更新，未重跑 A100 实机 |

`supported-drivers.json` 是驱动白名单与元数据的唯一来源，统一维护版本键、默认选择、源码时间戳，以及固化的提供者/固件包名。补丁顺序、逐补丁 SHA256、CMP 是否可用以及源码检查项由 [`patch-sets.json`](patch-sets.json) 按驱动版本选择。准备阶段据此生成 DKMS 配置及模块检查脚本，CMP 适配器和打包器共享相同元数据。`manifest.json` 仅保留 Suite 与 CMP 的完整性信息，不再重复定义 NVIDIA 版本；第三方上游文件保持原样。

其他版本直接拒绝。新增版本需要在 `patch-sets.json` 中提供已审阅的补丁集并适配源码检查，不能仅添加版本号。DKMS 对内核更新的自动构建不代表支持新的 NVIDIA 驱动版本。

Suite 与 NVIDIA 分别编号。DKMS 版本为 `2.2.0+nvidia.610.43.02`。正式发布构建使用 `1:2.2.0+nvidia.610.43.02.pkg<修订号>-<修订号>`；本地构建在 Debian revision 前追加 `.local.<source_identity 前 12 位十六进制>`，该标识由 `version.mk` 与有序补丁内容生成。两种形式在 Debian 与 Ubuntu 上完全相同。Debian epoch `1:` 用于保证从旧的 NVIDIA 版本优先编号方式正常升级，不属于 Suite 版本或归档文件名。原驱动提供者的版本依赖使用固化的 NVIDIA 发行版包版本。

面向 Debian/Ubuntu amd64 和由包管理器/DKMS 管理的 NVIDIA open 驱动；PF BAR Recover、PCI ACS Scope 均不是安装依赖。

## 获取源码

```sh
git clone --branch main --recurse-submodules https://github.com/ir1ka/nvidia-open-suite.git
cd nvidia-open-suite
```

已有检出执行 `git submodule update --init --recursive`。普通自动生成的 GitHub ZIP 不含 submodule；完整发行源码归档包含固定上游依赖。

## 快速使用

在本仓库目录执行。先生成 DKMS deb，再由 APT 安装并替换原驱动包；工作目录必须尚不存在。

```bash
# 默认读取本机已安装的 open DKMS 驱动版本；包元数据固化在 supported-drivers.json
./bin/nvidia-open-suite prepare --work /var/tmp/nvidia-suite-build-01
sudo apt install /var/tmp/nvidia-suite-build-01/packages/nvidia-open-suite-dkms_*.deb
```

构建机没有 NVIDIA 驱动时，显式指定受支持的驱动版本；提供者与固件元数据已在仓库中固化，构建过程不查询本机包：

```bash
./bin/nvidia-open-suite prepare --driver-version 610.43.02 \
  --work /var/tmp/nvidia-suite-build-610
./bin/nvidia-open-suite prepare --driver-version 620.70.06 \
  --work /var/tmp/nvidia-suite-build-620.70.06
./bin/nvidia-open-suite prepare --driver-version 620.70.10 \
  --work /var/tmp/nvidia-suite-build-620.70.10
```

正式发布构建加 `--release`，deb 版本中不再带本地构建标识：

```bash
./bin/nvidia-open-suite prepare --driver-version 610.43.02 --release \
  --work /var/tmp/nvidia-suite-release-610
```

每次构建生成一个同时适用于 Debian 与 Ubuntu 的通用 deb。`supported-drivers.json` 固化了 NVIDIA CUDA 仓库中每个受支持驱动与发行版组合（`debian13` 与 `ubuntu2404`）的官方包名和精确版本：

| 驱动 | Debian 提供者 / 固件 | Ubuntu 提供者 / 固件 |
| --- | --- | --- |
| 610.43.02 | `nvidia-kernel-open-dkms (= 610.43.02-1)` / `firmware-nvidia-gsp (= 610.43.02-1)` | `nvidia-dkms-open (= 610.43.02-1ubuntu1)` / `nvidia-firmware (= 610.43.02-1ubuntu1)` |
| 620.70.06 | `nvidia-kernel-open-dkms (= 620.70.06-1)` / `firmware-nvidia-gsp (= 620.70.06-1)` | `nvidia-dkms-open (= 620.70.06-1ubuntu1)` / `nvidia-firmware (= 620.70.06-1ubuntu1)` |
| 620.70.10 | `nvidia-kernel-open-dkms (= 620.70.10-1)` / `firmware-nvidia-gsp (= 620.70.10-1)` | `nvidia-dkms-open (= 620.70.10-1ubuntu1)` / `nvidia-firmware (= 620.70.10-1ubuntu1)` |

主包把全部固化提供者声明为带版本的 `Provides`，`Conflicts` 同时覆盖两个发行版的 open 与 proprietary 提供者包名，固件依赖按发行版给出精确版本备选（`|`）。prepare 和打包阶段都不读取 `dpkg-query` 或 `/etc/os-release`。固化版本是快照：仓库发布新版本后，需先更新 `supported-drivers.json`；prepare 会记录其哈希 `driver_registry_sha256`，注册表变化会在打包前被检测到。

已安装的官方提供者版本与固化版本一致时，可被干净替换，并保留依赖该精确名称和版本的元包；同一个 deb 服务两个发行版，但各自匹配不同的固化提供者身份。

### 驱动源码获取

Suite Git 仓库和发行源码归档仅包含集成代码、补丁和固定版本的 cmpunlocker 依赖，**不内置 NVIDIA open 驱动源码树**。构建的 `prepare` 阶段从 NVIDIA 官方 GitHub 下载对应受支持版本的 release tag 源码归档，随后解压和打补丁，不再要求固定的源码归档 SHA256。不再自动复用 `/usr/src/nvidia-*`；已安装驱动的检测仅用于选择版本和包元数据。

离线或外部修改过的源码归档可通过 `--archive /path/to/source.tar.gz` 提供，不要求与原始归档 SHA256 相同。归档顶层目录仍须为 `open-gpu-kernel-modules-<版本>`。也可使用 `--source /path/to/source` 提供完整且版本受支持的本地源码；两种选项互斥。

不再把 NVIDIA 原文件或执行 CMP 补丁后的文件与固定 SHA256 比较；用户提供的源码树默认视为正确，出错时正常报错退出。旧的上游文件清单、整树哈希和准备后的重新比对均已移除，不保留备用开关。仍保留版本白名单、安全解压、补丁应用和源码功能检查。已有补丁若冲突或重复应用，会明确报错，不再根据文件哈希自动跳过。Suite 完整性检查保留：`driver_registry_sha256`、`suite_manifest_sha256` 与 `patch_sets_sha256` 在打包前发现过期的 Suite 数据，`source_identity` 则对 `version.mk` 与有序补丁内容取哈希，为每次构建提供可复现的标识。由于提供的源码树默认视为正确，其本地内容改动不会计入 deb 版本号；构建标识仅覆盖 `version.mk` 与补丁。

不再维护必需源码文件清单。确认版本受支持后，准备阶段直接尝试打补丁；失败时提示源码结构或版本不匹配、补丁冲突或可能含预编译 RM，并保留补丁工具输出。这是可能原因提示，不会把所有失败都判定为预编译二进制；补丁成功也不代表后续编译必然成功。

生成的 **DKMS deb 必须包含下载后打好补丁的驱动源码**，供目标系统安装和内核更新时离线编译；这些阶段无需再次下载。可选 tools 包仅包含准备工具和补丁，不包含下载的驱动源码树。项目源码分发与可安装的 DKMS 驱动包属于不同层次。


## 三个阶段与包替换语义

| 阶段 | 执行内容 | 原 DKMS 注册 |
| --- | --- | --- |
| prepare | 检查/选择版本，复制完整源码、打补丁、校验并生成 deb | 不修改 |
| apt install | 根据 Provides/Conflicts/Replaces 替换原包；新包注册并编译 Suite DKMS | 原包管理的注册由其卸载脚本清理 |
| 可选 tools 包 | 提供 prepare/install/status 和测试，不自动配置驱动 | 不因安装工具包而改变 |

**DKMS 在安装成功时已经自动接管，不需要执行 enable 才激活。** 标准 `dh_dkms` 生成的 postinst 调用 DKMS 公共安装流程，注册、选择内核并构建安装五个模块；`AUTOINSTALL=yes` 负责后续内核更新时的自动构建。内核选择、缺少 headers 时的跳过和构建失败处理遵循目标系统 DKMS，安装成功不代替逐内核构建状态检查。

主包不再提供 enable/disable、boot 或 p2p 子命令，不提供自有 initramfs hook。默认 P2P 开关位于 `/etc/modprobe.d/nvidia-open-suite.conf`，作为 dpkg conffile 管理；升级保留用户修改。当前已加载模块不被主动切换。驱动进入 initramfs 与模块加载遵循发行版现有机制；更改 modprobe 配置后，按需执行 `update-initramfs -u -k all`。

带版本的 `Provides` 可以满足依赖该精确版本的元包；仅声明上游 `610.43.02` 不等同于发行版 `610.43.02-1`。主包同时以固化版本声明 Debian 的 `nvidia-kernel-open-dkms` 与 Ubuntu 的 `nvidia-dkms-open`，因此同一个 deb 可替换任一发行版的官方包。`Conflicts` 同时阻止两个发行版的其他 open/proprietary 提供者共存，`Replaces` 声明对所提供的包名的替换关系；APT 负责事务，不由套件启用命令卸载原驱动。

这些声明只作用于包管理，**不会清理手工 dkms add 注册**。安装前归属检查拒绝未受管的同名文件和 DKMS 源码；手工注册或残留需由管理员审阅迁移。可选安装入口同样只处理包管理的提供者：

```bash
sudo ./bin/nvidia-open-suite install --work /var/tmp/nvidia-suite-install-01
```

它包含 prepare 和 APT 安装，核验受包管理的原 open DKMS 提供者；只由 APT 移除声明冲突的受管包，不清理手工注册或自行回滚源码。`install --driver-version` 仍不绕过当前主机检查；同一个 deb 在 Debian 与 Ubuntu 上均可使用，`install` 仍会拒绝未受管或存在多个候选的 DKMS 注册。`--kernel` 仅选择检查哪个已安装原 DKMS ABI，不用于指定 DKMS deb 的运行内核；显式版本 prepare 不接受它。

APT 安装不会由 Suite 热重载 NVIDIA 或重启。磁盘模块与当前已加载模块可以暂时不同，切换在维护窗口安排。原第三方包自身的维护脚本属于其包行为；本机原包的 prerm 执行 dkms remove，主包不额外实现一套接管脚本。

CMP 补丁随新模块在匹配设备后续初始化时生效；P2P 默认允许符合资格的设备使用扩展路径。正常加载由 udev/系统负责，套件不提前 modprobe、不包装 udev。


## 功能范围

| 功能 | 范围 |
| --- | --- |
| cmpunlocker | 仅 610.43.02 profile；固定上游 commit 的原样脚本、constants.yaml 与 14 项原样补丁；按 CMP `10de:20c2` / `10de:2082` 选择 64GB/40GB profile，不按当前机器库存固化 |
| Full BAR1 PCIe P2P | 610.43.02、620.70.06 与 620.70.10；公共静态 BAR1 路径两端均开启、BAR1 ≥ 完整 FB 地址空间、静态映射成功、非 MIG/VF，并保留原生 NVLink 优先级 |
| Dynamic 小 BAR1 PCIe P2P | 610.43.02、620.70.06 与 620.70.10 构建均包含该补丁；默认关闭；RTX 30/40 仍无实机验证 |

P2P 启用不会伪造硬件兼容性；小 BAR1、MIG/VF 等不合格设备保持受保护。CMP 补丁含固件引导、寄存器与显存几何修改，不修改 GPU Flash。**其中 ECC reporting 会合成/覆盖状态，显示 enabled/scrubComplete 或 infoROM 版本不能证明真实 ECC 正确性或健康状态。**

610.43.02 profile 的 prepare 直接执行上游 driver/build.sh 的 prepare-only 工作副本，不执行上游 install.sh，安装默认启用 Gen2 开机 retrain 服务但不在当前会话启动；620 profiles 跳过 cmpunlocker，不安装 Gen2 服务；不配置 IOMMU、ACS、VFIO、PCI reset、直通或驱动热重载。驱动内 CMP Gen2 retrain 仍属于固定补丁集，会在相应设备初始化时执行。


## P2P 全局与逐设备配置

`RMFullBar1P2P` 是本补丁新增的数值开关，`1` 允许使用新增 BAR1 P2P 路径，`0` 关闭该路径；不接受设备列表。两端均需开启并通过 BAR1 覆盖完整显存、非 MIG/VF 等检查。关闭此开关不等于关闭 NVIDIA 原生 P2P 或 NVLink。

`NVreg_RegistryDwords` 和 `NVreg_RegistryDwordsPerDevice` 都是 NVIDIA 原有参数，分别用于全局默认值和逐 GPU 覆盖。逐设备选择直接使用原接口，不作为本工具的设备列表功能。

例如，修改主包的 `/etc/modprobe.d/nvidia-open-suite.conf`，全局关闭，仅为两张卡开启：

```conf
options nvidia NVreg_RegistryDwords="RMFullBar1P2P=0;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;" NVreg_RegistryDwordsPerDevice="pci=0000:16:00.0;RMFullBar1P2P=1;pci=0000:17:00.0;RMFullBar1P2P=1;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;"
```

或者全局开启，仅为一张卡关闭：

```conf
options nvidia NVreg_RegistryDwords="RMFullBar1P2P=1;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;" NVreg_RegistryDwordsPerDevice="pci=0000:16:00.0;RMFullBar1P2P=0;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;"
```

每个 `pci=` 开始一个设备配置段，后续键值对作用于该 GPU，直到下一个 `pci=`；这里使用完整 domain:bus:slot.function 地址。PCI 总线编号变化后须同步修改。配置只在后续模块加载时读取，不改变已加载模块。

配置前合并已有 NVIDIA registry 键，避免丢失其他参数。不要在多个文件中重复设置同一个字符串参数：它们不会自动按内部键合并。写好后执行 `sudo update-initramfs -u -k all`，在维护窗口下次正常加载驱动时生效；无需重新编译。`RMFullBar1P2P` 需配合本补丁模块，给原版 NVIDIA 驱动添加该键不会获得此功能。


## 主包与可选工具包

- `nvidia-open-suite-dkms`：完整已打补丁源码、dkms.conf、必要构建/校验脚本、默认 modprobe conffile、许可证和手册。包含默认 Gen2 服务；没有测试、管理命令或补丁准备工具。
- `nvidia-open-suite-tools`：prepare/install/status 命令、补丁、准备/打包工具及测试。通过 Suggests 可选关联主包；构建机不需要安装主包或 GSP 固件。安装此包本身不注册 DKMS、不改变 P2P 配置。

```bash
# 目标主机：只安装驱动主包
sudo apt install ./nvidia-open-suite-dkms_*.deb
# 可选：安装准备、打包与测试工具
sudo apt install ./nvidia-open-suite-tools_*.deb
```

主包使用 debhelper compat 13、`dh_dkms` 与标准 DKMS 维护脚本。GSP 固件独立精确依赖，按发行版各有一个固化备选，不再从 DKMS 版本推导。`Provides` 同时声明两个发行版的固化 open 提供者替代包（Debian 为 `nvidia-kernel-open-dkms`，Ubuntu 为 `nvidia-dkms-open`）；不再宣称其他别名或未使用的 `nvidia-kernel-VERSION` 能力。`Replaces` 同时包含这两个提供者包。`Conflicts` 仍阻止两个发行版的闭源、其他 NVIDIA DKMS 提供者及旧 BAR1 P2P 包同时安装，因为它们安装相同的内核模块名；不表示 Suite 提供或替代这些包。工具包保留针对旧 Suite 主包的版本化 `Breaks`/`Replaces`，用于迁移拆包前的工具文件。内核选择和签名遵循系统 DKMS。


## 动态 BAR1 P2P（可选；RTX 30/40 系列为预览功能）

full BAR1 路径默认开启，但要求两端完整映射和设备准入条件满足。BAR1 小于显存时，可在已有 NVIDIA modprobe 配置中增加：

```conf
options nvidia NVreg_RMDynamicBar1P2P=1
```

动态路径默认关闭，目前准入 Ampere、Ada 和 TU102，保留非兼容设备、VF/MIG、机密计算等保护。它为共享分配建立有限 BAR1 窗口，不是把全部显存同时映射进小 BAR。窗口不足会返回分配失败；应用应释放窗口或减少同时共享的显存。远端原子操作不支持；managed 内存不新增直接 P2P 路径。混合 full/dynamic 和跨型号组合不能保证可用；A100 与 2080 Ti 的 CUDA 跨型号访问当前不可用。RTX 30/40 系列没有测试硬件，仅做静态分析与编译检查，不能据此承诺 CUDA/GSP 接受、性能或稳定性。

### 设备与验证范围

| 设备 | 动态 small BAR1 P2P 状态 |
| --- | --- |
| A100 PCIe 40GB（GA100） | 已在两张卡的同型号配对上实机测试，BAR1 临时缩至 256MiB；覆盖正确性、带宽/延迟、窗口耗尽及正常/异常退出清理 |
| RTX 2080 Ti（TU102） | 已在两张卡的同型号配对上实机测试，256MiB BAR1；测试卡为改装 22GB 显存型号，测试时禁用 NVLink，走 PCIe |
| GeForce RTX 30 系列（GA10x，包括 RTX 3090） | **预览支持**；原 Ampere 准入已包含该系列，补充静态覆盖；没有实机验证 |
| GeForce RTX 40 系列（AD10x） | **预览支持**；新增 Ada 动态准入；没有实机验证 |
| RTX 4090 48GB（AD102，改装显存） | **预期支持，预览功能**；无此型号测试环境、未经实机验证；要求驱动正确识别显存，且满足动态小 BAR1 的全部准入条件 |

上述 A100/2080 Ti 的 dynamic BAR1 结果是此前 610.43.02 版本的实机结果。620.70.06 与 620.70.10 均包含移植后的 dynamic 补丁，已通过编译与源码 fixture；full BAR1 实机结果由 620.70.06 产生，尚未用 620.70.10 重跑，两个 620 profile 均未做 dynamic BAR1 实机验证；30/40 系列扩展同样未做 GPU 运行测试。所有设备仍须满足窗口预算、非静态小 BAR1、非 VF/MIG/机密计算等限制；不支持的架构继续拒绝。不同型号或跨架构配对不在已验证范围，不能从表中推断互通；full BAR1 路径与准入条件不变。

配置在后续加载模块时读取，不会在线修改已加载驱动。按发行版要求更新 initramfs，并在维护窗口切换模块。原版 NVIDIA 驱动不会因增加这些参数而获得补丁功能。

## 卸载与恢复原包

在维护窗口通过 APT 移除 Suite，并安装目标发行版同版本的原 open DKMS 包；确认 headers、用户态和 GSP 版本匹配。不要同时安装两种驱动提供者。Suite 不自动热卸载正在使用的模块、不自动重启。

## 构建与测试

prepare 需要 Python 3、Bash、Git、patch、make、C/C++ 编译器、debhelper、dh-sequence-dkms。DKMS 构建另需目标内核 headers；用户态和 GSP 必须匹配所选驱动版本（610.43.02、620.70.06 或 620.70.10）。GPU 测试程序需要 CUDA toolkit；普通 `make check` 不加载驱动或更改设备。

```sh
make check
make check-source SOURCE=/path/to/prepared/source
make check-source-620 SOURCE=/path/to/prepared/620/source
```

DKMS 更新内核后自动尝试重编译；缺少 headers、接口不兼容或签名不被信任仍可能失败。Secure Boot 的签名由目标系统 DKMS/密钥配置负责。安装包不包含私钥或专有 NVIDIA 用户态/GSP 固件。

### 维护中的构建与测试入口

- `make check`：非特权单元测试及源码复制检查，包含安装后的工具包布局。
- `make check-source SOURCE=/path/to/prepared/source`：610 源码级测试，不加载驱动。
- `make check-source-620 SOURCE=/path/to/prepared/source`：620 源码级测试（driver/registry/lifetime/dynamic），不加载驱动。
- `tests/container-dynamic-build.sh`：在临时容器内准备 deb 并编译五个模块。指定 `TARGET_KERNEL`、`TARGET_HEADERS` 和 `SOURCE_ARCHIVE`；可选的 `DRIVER_VERSION` 默认从版本列表读取。提供者与固件元数据来自 `supported-drivers.json`。将仓库挂载到 `/source`、空输出目录挂载到 `/out`，并提供目标头文件及构建依赖。不需要安装驱动或访问 GPU。
- `tests/check_debs.py DRIVER.deb TOOLS.deb`：只读检查包内容、双发行版提供者包名、固化固件备选及维护脚本，不安装。
- `tests/container-apt-provider.sh`：使用模拟 DKMS 的可选 APT 归属及替换回归测试，仅限临时容器，不属于普通源码检查。设置 `DISTRO=debian|ubuntu`、`DRIVER=<受支持版本>`、`DEB_PATH`、`TOOLS_PATH` 和 `OUT`。
- `tests/container-dkms-build.sh`：在临时容器内使用发行版最新内核 headers 执行真实 DKMS 构建与安装。设置 `DISTRO=debian|ubuntu`、`DRIVER=<受支持版本>`、`DEB_PATH` 和 `OUT`。固件包为精确版本 fixture；APT、dpkg、`dh_dkms`、DKMS 和内核构建均为真实执行。要求五个模块完成编译、签名并安装，并检查模块版本与 P2P 标记；不加载模块、不访问 GPU。
- `make check-gen2`：使用模拟 PCI 路径的 Gen2 行为测试，仅限临时 root 容器。
- `tests/hardware/`：显式 GPU 测试，需要另行安排维护窗口，不由源码或打包检查执行。

已移除依赖历史交付物及固定内核 ABI 的旧容器脚本。构建时间从所选版本配置读取，模块检查中的 Suite 版本从项目元数据生成。补丁上下文和测试数据中的版本文字有实际用途，不是独立配置。文件归属、目标 ABI 和构建快照检查继续保留。

## 第三方依赖与署名

- 必需上游：[amoghmunikote/cmpunlocker](https://github.com/amoghmunikote/cmpunlocker)，固定提交 `2c7e2ecd7944e791fec040d2680036beb4a9327b`，GPL v2，位于 `vendor/cmpunlocker`。使用上游准备脚本、14 项补丁、常量和 Gen2 行为；仅在工作副本加入 prepare-only 适配，再叠加 Suite 补丁。不执行其安装器、GRUB 或 passthrough 部署。不需要另装 cmpunlocker deb。原始 LICENSE 和 CREDITS 保留。
- 驱动源码：[NVIDIA/open-gpu-kernel-modules](https://github.com/NVIDIA/open-gpu-kernel-modules)，610.43.02、620.70.06 与 620.70.10。发行版本在 `supported-drivers.json`，官方 GitHub URL 根据版本号生成；许可证在 `licenses/NVIDIA-COPYING`，保留各文件原始署名。
- 动态映射参考：[Duanyll/open-gpu-kernel-modules](https://github.com/Duanyll/open-gpu-kernel-modules/tree/8edb5f6c36f39a45cb6df0b8ac19bd42ece80235)，参考 allocation-relative encoder/call-site 方法，窗口管理及守卫由 Suite 重写；不是运行依赖。上游 COPYING 保留 NVIDIA MIT/GPLv2 说明。

本项目并非 NVIDIA 或 cmpunlocker 官方发行。Suite 自有集成代码采用 GPL v2；上游代码保留其原始许可证。上游依赖自身附带的文件保留原样，供校验和重现，不代表本项目的开发历史。

## 交流与维护

维护者：IriKa Qiu（[ir1ka](https://github.com/ir1ka)）。通过 [Issues](https://github.com/ir1ka/nvidia-open-suite/issues) 报告问题与讨论，通过 [Pull Requests](https://github.com/ir1ka/nvidia-open-suite/pulls) 提交改进。安全问题请先请求私密渠道，不要在公开 issue 中附上漏洞细节或密钥。

本项目采用 GPL v2；保留所有第三方原始许可证和署名。

## PCIe P2P 实测结果

Suite 数据测于 2026-11-08，CUDA Samples v13.3 于 2026-11-09 重新测试。环境为 **Debian 13**、内核 `6.12.115+deb13.1-amd64`、Suite 2.1.0 / NVIDIA 610.43.02。PEX 88096 下连接两张 A100 PCIe 40 GB（64 GiB BAR1、PCIe Gen4 x16）和两张改装为 22 GB 的 RTX 2080 Ti（256 MiB BAR1、PCIe Gen3 x16）。结果仅代表本机，不保证其他硬件表现相同。

测试前确认 GPU 空闲，临时关闭 NVLink 并开启动态 BAR1 P2P；A100 使用 full-BAR1 路径，RTX 使用动态映射。未修改 ACS 或 BAR 大小。测试后恢复默认参数及 nvidia-persistenced：Suite 保持加载，NVLink 恢复，动态 BAR1 关闭。A100↔2080 Ti 跨型号 CUDA P2P 仍不支持。

**两种延迟的含义不同。** [CUDA Samples v13.3 p2pBandwidthLatencyTest](https://github.com/NVIDIA/cuda-samples/blob/v13.3/cpp/5_Domain_Specific/p2pBandwidthLatencyTest/p2pBandwidthLatencyTest.cu) 用 CUDA Events 测量连续排队的 100 次 16 字节复制，输出平均 GPU 复制延迟。我们的延迟测试测量 GPU 内核内 ping-pong 往返、依赖式远端读以及写入/系统屏障。RTT 除以二不等于实际测得的单向延迟。

| 测试与指标 | A100 两卡 | RTX 2080 Ti 两卡 |
|---|---:|---:|
| CUDA Samples CE 写入带宽，GB/s | 19.54–19.55 | 13.16 |
| CUDA Samples 双向合计带宽，GB/s | 38.22–39.00 | 25.90–25.91 |
| CUDA Samples CE 读取带宽，GB/s | 22.29–22.33 | 13.13 |
| CUDA Samples GPU 写入复制延迟，µs | 2.530 / 2.460 | 1.500 / 1.425 |
| CUDA Samples GPU 读取复制延迟，µs | 13.670 / 13.525 | 5.910 / 5.970 |
| Suite CE 复制带宽，GB/s | 25.69 | 13.33 |
| Suite 双向 CE 合计带宽，GB/s | 43.69 | 22.94 |
| Suite 往返延迟 P50 / P95 / P99，µs | 2.402 / 2.930 / 2.998 | 1.676 / 2.064 / 2.125 |
| Suite 依赖式远端读 P50 / P95 / P99，µs | 1.122 / 1.178 / 1.940 | 1.060 / 1.082 / 1.089 |
| Suite 远端写＋系统屏障 P50 / P95 / P99，µs | 2.272 / 2.735 / 2.804 | 1.571 / 1.601 / 2.110 |
| Suite 空系统屏障 P50 / P95 / P99，µs | 2.197 / 2.269 / 2.336 | 1.504 / 1.756 / 1.818 |

Samples v13.3（提交 `b7c5481c556c3fe98db060207ecaa41a4b9a9abc`）使用 CUDA toolkit 13.3.73 编译，**未修改上游源码**，使用默认复制引擎及 `--numElems=8388608`（32 MiB）；`--p2p_read` 增加读取矩阵，不改变双向带宽测试。两种模式均交替运行两组卡十轮，丢弃前两轮。表中 Samples 数据为各非对角矩阵单元八次结果的中位数；复制延迟的斜杠分别列出两个单元。A100 单向写入实际范围为 **15.97–26.29 GB/s**，双向为 **31.89–51.53 GB/s**；RTX 对应范围为 13.16–13.17 和 25.89–25.92 GB/s。未锁频；Samples 每批仅复制五次，上游也提示 GPU Boost 会影响结果，不能把这些中位数当成吞吐上限。

Suite 带宽来自此前验证：32 MiB × 64 次，单向用 CUDA Events 计时 `cudaMemcpyAsync(cudaMemcpyDefault)`，双向用包含提交和同步的 CPU 墙钟时间。Samples 则用 delay 内核等待提交完成后开始 GPU Event 计时，因此这不是相同统计条件下的性能对照。两种测试均确认 P2P 可用；表中排除了禁用 P2P 和矩阵对角线的结果。

Suite 延迟交替运行 24 轮，每轮每张卡预热 200 ms，测试两个发起方向；丢弃前两轮及每方向 2048 次中的前 128 次，每组每项共 84,480 个样本。使用 `clock64()` 并按每个内核的总周期数/总时长校准；A100 的逐操作 `globaltimer` 存在约 1.024 µs 量化，因此未用它计算最终分布。数据包含计时开销，其中位数约为 A100 32 ns、RTX 24 ns。依赖读链、写入结果及不调用 cudaDeviceReset 的正常退出清理均通过。

RTT 测量期间，A100 有效 SM 时钟约 1410 MHz，RTX 中位数约 1874 MHz（1830–1905 MHz）。RTT 中位数差约 0.727 µs，空系统屏障差约 0.693 µs，远端读仅差约 0.063 µs，支持 GPU 侧同步及频率差异为主要贡献者。但尚未独立控制架构和映射模式，不能据此确定纯链路延迟；各项开销会重叠，不能简单相加。仅发出写入的时间接近计时开销，不表示数据已经到达对端。

[硬件测试说明](https://github.com/ir1ka/nvidia-open-suite/blob/main/tests/hardware/README.md) 提供编译与复现方法。`tests/hardware/` 下的自有测试程序和分析脚本**仅保存在 Git/源码中，DKMS deb 和 tools deb 均不包含**。CUDA Samples 源码、二进制及原始实验日志不进入仓库或软件包；安装和常规源码测试不会自动运行 GPU 测试。
