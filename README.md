# NVIDIA Open Suite User Manual

**English** | [Chinese](README.zh-CN.md)

**Distribution validation:** Suite packaging and real DKMS builds are validated on Debian 13 and Ubuntu 24.04 with the newest kernel headers of each distribution, and the Ubuntu APT transaction replaces `nvidia-dkms-open` while preserving `nvidia-driver-open`. Both 620.70.06 and 620.70.10 are supported independently. The full-BAR1 runtime results were obtained with 620.70.06 on an A100 host; 620.70.10 is an upstream patch-level update with the same patch set and has not been rerun on that host.

CMP unlocking and PCIe P2P integration for NVIDIA open drivers. Suite is maintained on `main` with its own version (**2.2.0**); future release tags use `v<suite-version>`. Historical driver-baseline branches and tags remain available as archives, not parallel development branches.

## Supported NVIDIA open versions

The machine-readable allowlist is [`supported-drivers.json`](supported-drivers.json). Only listed versions with a matching reviewed patch/source profile may be prepared or packaged into deb files. Both automatic detection and explicit `--driver-version` selection enforce this list; local source and offline archives do not bypass it.

| NVIDIA open version | Suite version | Status | Distribution validation |
| --- | --- | --- | --- |
| 610.43.02 | 2.2.0 | Supported; RTX 30/40 dynamic small BAR1 remains preview | Debian 13 only |
| 620.70.06 | 2.2.0 | Supported; full and dynamic BAR1 only (CMP unlock remains 610.43.02-only) | Debian 13 and Ubuntu 24.04 packaging and real DKMS builds; Ubuntu 24.04 provider replacement and A100 full BAR1 runtime |
| 620.70.10 | 2.2.0 | Supported; full and dynamic BAR1 only (CMP unlock remains 610.43.02-only) | Debian 13 and Ubuntu 24.04 packaging and real DKMS builds; upstream patch-level update, no A100 runtime rerun |

`supported-drivers.json` is the sole driver allowlist and metadata source: it owns the version key, default selection, source timestamp, and pinned provider/firmware package names. Patch order, per-patch SHA256 values, CMP availability, and source checks are selected per driver from [`patch-sets.json`](patch-sets.json). Preparation renders DKMS and module-check templates from the selected profile; the CMP adapter and package builder use the same metadata. `manifest.json` retains Suite-wide and CMP integrity metadata, not a second NVIDIA version. Third-party upstream files remain unmodified.

Other NVIDIA versions are rejected. Adding a row requires a matching reviewed patch set in `patch-sets.json` and adapted source checks, not merely adding a version string. Kernel updates handled by DKMS do not add support for new NVIDIA driver versions.

Suite and NVIDIA versions are separate. DKMS identifies this build as `2.2.0+nvidia.610.43.02`. Release builds use `1:2.2.0+nvidia.610.43.02.pkg<revision>-<revision>`; local builds append `.local.<first 12 hex of source_identity>` before the Debian revision, where the identity is derived from `version.mk` plus the ordered patch contents. Both forms are identical on Debian and Ubuntu. The Debian epoch `1:` ensures upgrades from the old NVIDIA-version-first package scheme; it is not part of the Suite version or archive filename. Versioned stock-provider dependencies use the pinned NVIDIA distribution package versions.

For Debian/Ubuntu amd64 systems using a package-managed NVIDIA open DKMS driver. PF BAR Recover and PCI ACS Scope are independent projects and are not dependencies.

## Get the source

```sh
git clone --branch main --recurse-submodules https://github.com/ir1ka/nvidia-open-suite.git
cd nvidia-open-suite
```

For an existing checkout, run `git submodule update --init --recursive`. GitHub's automatically generated ZIP archives omit submodules; the complete release source archive includes the pinned dependencies.

## Quick start

Run from this repository. Prepare a DKMS package, then install it through APT to replace the original driver provider. The work directory must not already exist.

```sh
# Detect the installed open DKMS driver version; package metadata is pinned in supported-drivers.json.
./bin/nvidia-open-suite prepare --work /var/tmp/nvidia-suite-build-01
sudo apt install /var/tmp/nvidia-suite-build-01/packages/nvidia-open-suite-dkms_*.deb
```

On a build host without the driver, select a supported version; provider and firmware metadata is pinned in the repository and the build never queries host packages:

```sh
./bin/nvidia-open-suite prepare --driver-version 610.43.02 \
  --work /var/tmp/nvidia-suite-build-610
./bin/nvidia-open-suite prepare --driver-version 620.70.06 \
  --work /var/tmp/nvidia-suite-build-620.70.06
./bin/nvidia-open-suite prepare --driver-version 620.70.10 \
  --work /var/tmp/nvidia-suite-build-620.70.10
```

Release builds pass `--release` to omit the local-only build identity from the deb version:

```sh
./bin/nvidia-open-suite prepare --driver-version 610.43.02 --release \
  --work /var/tmp/nvidia-suite-release-610
```

Each build produces one universal deb for both Debian and Ubuntu. `supported-drivers.json` pins the official NVIDIA CUDA repository packages for every supported driver and distribution combination (`debian13` and `ubuntu2404`):

| Driver | Debian provider / firmware | Ubuntu provider / firmware |
| --- | --- | --- |
| 610.43.02 | `nvidia-kernel-open-dkms (= 610.43.02-1)` / `firmware-nvidia-gsp (= 610.43.02-1)` | `nvidia-dkms-open (= 610.43.02-1ubuntu1)` / `nvidia-firmware (= 610.43.02-1ubuntu1)` |
| 620.70.06 | `nvidia-kernel-open-dkms (= 620.70.06-1)` / `firmware-nvidia-gsp (= 620.70.06-1)` | `nvidia-dkms-open (= 620.70.06-1ubuntu1)` / `nvidia-firmware (= 620.70.06-1ubuntu1)` |
| 620.70.10 | `nvidia-kernel-open-dkms (= 620.70.10-1)` / `firmware-nvidia-gsp (= 620.70.10-1)` | `nvidia-dkms-open (= 620.70.10-1ubuntu1)` / `nvidia-firmware (= 620.70.10-1ubuntu1)` |

The main package declares every pinned provider as a versioned `Provides`, conflicts with both distributions' open and proprietary provider names, and depends on firmware with one exact-version alternative per distribution. `dpkg-query` and `/etc/os-release` are not consulted during preparation or packaging. The pinned versions are a snapshot: when a repository publishes a newer package, update `supported-drivers.json`; prepared sources record its hash as `driver_registry_sha256`, so a changed registry is detected before packaging.

An installed official provider is replaced cleanly when its version equals the pinned alternative; metapackage dependencies on that exact name and version are then retained. The same deb serves Debian and Ubuntu, but they consume different pinned provider identities.

### Driver source acquisition

The Suite Git repository and release source archive contain integration code, patches, and the pinned cmpunlocker dependency, **not a bundled NVIDIA open driver source tree**. During `prepare`, the build downloads NVIDIA's official GitHub release-tag source archive for the selected supported version before extraction and patching, without a pinned archive SHA256 check. A complete installed `/usr/src/nvidia-*` tree is no longer implicitly reused. Installed-driver detection selects the version and provider metadata, not the source contents.

For offline or externally modified source archives, pass `--archive /path/to/source.tar.gz`; there is no pristine-archive checksum requirement. Archives must retain the `open-gpu-kernel-modules-<version>` top-level directory. Alternatively, use `--source /path/to/source` for a complete local tree matching a supported version. The options are mutually exclusive.

Externally modified NVIDIA source is accepted without comparing original or CMP-patched files against canonical SHA256 values, and a user-supplied source tree is trusted as-is. The upstream file inventory, full-tree hashing, and post-preparation re-hash comparison are removed, not retained behind a switch. Supported-version, safe-extraction, patch-application, and functional source checks remain. Existing conflicting or already-applied patches may fail explicitly; the builder does not silently skip them based on hashes. Suite integrity checks remain: `driver_registry_sha256`, `suite_manifest_sha256`, and `patch_sets_sha256` detect stale suite data before packaging, while `source_identity` hashes `version.mk` and the ordered patch contents to give each build a reproducible identity. Because a supplied tree is trusted as-is, local content changes are not folded into the deb version; the identity covers `version.mk` and the patches only.

There is no required-source file inventory. After verifying the supported version, preparation attempts the patches directly. Failures report source-layout/version mismatch, conflicting patches, or possible precompiled RM objects and retain the patch tool output. This is not a definitive binary-content diagnosis; a successful patch phase also does not guarantee compilation.

The generated **DKMS deb necessarily includes the downloaded and patched driver source** so DKMS can compile at installation and after kernel updates without downloading source again. The optional tools package contains preparation tools and patches, not the downloaded driver tree. This distinction applies to project source distribution versus the installable DKMS driver package.


## Preparation, installation, and kernel updates

| Stage | Action | Original DKMS registration |
| --- | --- | --- |
| prepare | Select and validate source, apply patches, validate, and build deb packages | Unchanged |
| apt install | Replace conflicting provider packages and register/build Suite through DKMS | Removed by the original package's removal scripts |
| Optional tools package | Provide preparation, installation, status, and test tools | Installing tools alone changes nothing |

**The DKMS package activates automatically on installation; no enable command is needed.** Standard `dh_dkms` maintainer scripts use the distribution's DKMS installation process to register, select kernels, and build/install all five modules. `AUTOINSTALL=yes` requests rebuilds after kernel updates. Kernel selection, missing headers, build failures, and signing follow the target system's DKMS behavior; a successful package installation is not proof that every kernel has built successfully.

The main package has no enable/disable, boot, or p2p management commands and no custom initramfs hook. `/etc/modprobe.d/nvidia-open-suite.conf` contains the default P2P policy and is a dpkg conffile, preserving administrator changes on upgrades. Installation does not hot-reload the running driver. Module loading and inclusion in initramfs follow the distribution's existing mechanisms. After configuration changes, update initramfs as appropriate with `sudo update-initramfs -u -k all` and load the new driver during a maintenance window.

Versioned `Provides` can satisfy exact distribution-version dependencies; upstream version `610.43.02` alone is not equivalent. The package simultaneously provides the Debian `nvidia-kernel-open-dkms` and Ubuntu `nvidia-dkms-open` open-provider names at the pinned NVIDIA CUDA repository versions, so one deb replaces either distribution's official package. `Conflicts` prevents simultaneous provider installation across both distributions, and `Replaces` declares replacement of the provided names. APT performs the transaction. These declarations do not remove manually registered DKMS trees. Ownership checks reject unmanaged conflicting files or source trees; administrators must review such installations before migration.

An optional installation entry point combines preparation and APT installation:

```sh
sudo ./bin/nvidia-open-suite install --work /var/tmp/nvidia-suite-install-01
```

It verifies the installed package-managed open DKMS provider and does not remove manual registrations or implement a separate source rollback. `install --driver-version` does not bypass host checks. A single deb is valid on both Debian and Ubuntu; `install` still refuses unmanaged or ambiguous DKMS registrations. `--kernel` selects the installed original DKMS ABI to inspect; it does not constrain the generated DKMS package to a runtime kernel and is not accepted by explicit-version preparation.

Suite does not reboot or hot-reload NVIDIA during installation. Original provider maintainer scripts still perform their own package operations. CMP changes take effect during subsequent initialization of matching GPUs. Normal loading is handled by udev/the operating system; Suite does not wrap udev or preload NVIDIA.

## Included features

| Feature | Scope |
| --- | --- |
| cmpunlocker | 610.43.02 profile only; pinned upstream scripts, constants, and all 14 patches; select 64GB/40GB profiles for CMP `10de:20c2` / `10de:2082`, independently of build-host inventory |
| Full BAR1 PCIe P2P | 610.43.02, 620.70.06 and 620.70.10; both endpoints opt in, BAR1 covers the complete framebuffer address space, static mapping succeeds, and eligibility checks pass; native NVLink retains priority |
| Dynamic small BAR1 PCIe P2P | 610.43.02, 620.70.06 and 620.70.10 builds include the patch; disabled by default; RTX 30/40 hardware remains unvalidated |

P2P configuration does not manufacture hardware compatibility. Unsupported small-BAR devices and VF/MIG configurations remain protected. CMP patches modify firmware boot, registers, and memory geometry, but do not flash GPU firmware. **ECC reporting patches synthesize or override reported state: enabled/scrubComplete or infoROM version output does not establish actual ECC correctness or hardware health.**

For the 610.43.02 profile, preparation directly runs a prepare-only working copy of upstream `driver/build.sh`, not upstream `install.sh`, and the package enables the Gen2 boot retrain service by default without starting it in the current session. The 620 profiles skip cmpunlocker and ship no Gen2 service. It does not configure GRUB, IOMMU, ACS, VFIO, PCI reset, passthrough, or driver hot-reloading. The upstream in-driver CMP Gen2 retrain patch also remains part of the pinned patch set and runs during applicable device initialization.

## Global and per-device full BAR1 policy

`RMFullBar1P2P` is the new numeric registry key: `1` permits the added full BAR1 path and `0` disables it. It does not accept a device list. Both endpoints must enable it and pass eligibility checks. Disabling it does not disable NVIDIA's native P2P or NVLink.

`NVreg_RegistryDwords` and `NVreg_RegistryDwordsPerDevice` are existing NVIDIA parameters for global defaults and per-GPU overrides. Use those interfaces directly; Suite does not add a device-list management mechanism.

For example, edit `/etc/modprobe.d/nvidia-open-suite.conf` to disable globally and enable two devices:

```conf
options nvidia NVreg_RegistryDwords="RMFullBar1P2P=0;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;" NVreg_RegistryDwordsPerDevice="pci=0000:16:00.0;RMFullBar1P2P=1;pci=0000:17:00.0;RMFullBar1P2P=1;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;"
```

Or enable globally and disable one device:

```conf
options nvidia NVreg_RegistryDwords="RMFullBar1P2P=1;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;" NVreg_RegistryDwordsPerDevice="pci=0000:16:00.0;RMFullBar1P2P=0;RmForceEnableGen2=1;RMPcieLinkSpeed=0x1;"
```

Each `pci=` begins a device section, lasting until the next `pci=`. Use the complete domain:bus:slot.function address and update it if bus numbering changes. Merge existing registry keys before editing; repeated string parameters in multiple files are not merged by their internal keys. Configuration is read on subsequent module loads, not applied to the running driver. Update initramfs as required. Adding these keys to an unpatched NVIDIA driver does not add Suite functionality.

## Packages

- `nvidia-open-suite-dkms`: complete patched source, DKMS configuration, necessary build/validation scripts, default modprobe conffile, Gen2 service, licenses, and manuals. No preparation commands or test tools.
- `nvidia-open-suite-tools`: prepare/install/status commands, patches, packaging helpers, and tests. It optionally suggests the main package; installing tools alone does not register DKMS or change P2P policy. A build host does not need the driver package or GSP firmware installed.

```sh
sudo apt install ./nvidia-open-suite-dkms_*.deb
# Optional preparation and test tools:
sudo apt install ./nvidia-open-suite-tools_*.deb
```

Packaging uses debhelper compatibility level 13, `dh_dkms`, and standard DKMS maintainer scripts. GSP firmware has its own exact-version dependency with one pinned alternative per distribution; it is never inferred from the DKMS version. `Provides` advertises both distributions' pinned open-provider replacements (`nvidia-kernel-open-dkms` on Debian and `nvidia-dkms-open` on Ubuntu); unsupported aliases and the unused `nvidia-kernel-VERSION` capability are not advertised. `Replaces` names both provided packages. `Conflicts` additionally blocks both distributions' proprietary/alternative NVIDIA DKMS providers and legacy BAR1 P2P packages because they install the same kernel module names; it does not claim to provide or replace those packages. The tools package retains versioned `Breaks`/`Replaces` for files moved out of older Suite main packages. Kernel selection and signing use system DKMS.

## Dynamic small BAR1 P2P (optional; RTX 30/40 preview)

The full BAR1 path is enabled by default but requires complete mappings at both endpoints. When BAR1 is smaller than VRAM, add the following to the existing NVIDIA modprobe configuration to opt into dynamic mappings:

```conf
options nvidia NVreg_RMDynamicBar1P2P=1
```

The dynamic path is disabled by default and admits Ampere, Ada, and TU102, retaining guards for incompatible devices, VF/MIG, confidential computing, and other unsupported configurations. It maps shared allocations into a limited BAR1 window rather than mapping all VRAM simultaneously. Exhausting the window returns allocation failure; applications must release mappings or reduce concurrently shared memory. Remote atomics are unsupported, and this feature adds no direct managed-memory P2P path. Mixed full/dynamic and cross-model combinations are not guaranteed; CUDA peer access between A100 and RTX 2080 Ti is currently unavailable.

### Hardware and validation scope

| Device | Dynamic small BAR1 P2P status |
| --- | --- |
| A100 PCIe 40GB (GA100) | Hardware-tested with a same-model two-card pair and BAR1 temporarily reduced to 256MiB: correctness, bandwidth/latency, window exhaustion, normal/abnormal process-exit cleanup |
| RTX 2080 Ti (TU102) | Hardware-tested with a same-model two-card pair and 256MiB BAR1; modified 22GB VRAM cards, with NVLink disabled for PCIe testing |
| GeForce RTX 30 series (GA10x), including RTX 3090 | **Preview**; already admitted by the Ampere gate, with additional static coverage; no hardware validation |
| GeForce RTX 40 series (AD10x) | **Preview**; Ada admission added; no hardware validation |
| RTX 4090 48GB (AD102, modified VRAM) | **Expected support, preview only**; no test hardware or hardware validation. The driver must correctly recognize VRAM and all dynamic small BAR1 eligibility checks must pass |

A100/RTX 2080 Ti dynamic-BAR1 results are from earlier 610.43.02 versions. Both 620.70.06 and 620.70.10 include the ported dynamic patch and pass compilation plus the source fixtures. Full-BAR1 runtime results were produced with 620.70.06 and have not been rerun with 620.70.10; no dynamic-BAR1 GPU runtime validation was performed for either 620 profile. The RTX 30/40 extension received static analysis and compilation checks only, with no new GPU runtime tests. These checks do not establish CUDA/GSP acceptance, performance, or stability on untested cards. Every device remains subject to window budgeting and eligibility checks, including rejection of unsupported static-small-BAR, VF/MIG, confidential-computing, and architecture configurations. Cross-model or cross-architecture interoperability must not be inferred from the table. The existing full BAR1 path and its guards are unchanged.

Changes take effect on a later module load. Update initramfs according to the distribution and schedule the driver transition during a maintenance window. Unpatched drivers do not gain this functionality from configuration alone.

## Removal and restoring the original provider

During a maintenance window, remove Suite through APT and reinstall the distribution's original open DKMS provider of the matching version. Match kernel headers, user-space libraries, and GSP firmware. Do not install both providers simultaneously. Suite does not automatically unload modules in use or reboot.

## Build and checks

Preparation requires Python 3, Bash, Git, patch, make, C/C++ compilers, debhelper, and dh-sequence-dkms. DKMS compilation also requires target kernel headers. User-space and GSP versions must match the selected driver version (610.43.02, 620.70.06 or 620.70.10). GPU test programs require the CUDA toolkit; ordinary `make check` does not load drivers or change devices.

```sh
make check
make check-source SOURCE=/path/to/prepared/source
make check-source-620 SOURCE=/path/to/prepared/620/source
```

DKMS attempts automatic rebuilds after kernel updates. Missing headers, incompatible interfaces, or untrusted signatures can still prevent use. Secure Boot signing follows the target system's DKMS/key configuration. Packages contain no private signing keys or proprietary NVIDIA user-space/GSP firmware.

### Maintained build and test entry points

- `make check`: unprivileged unit and source-copy checks, including the installed toolkit layout.
- `make check-source SOURCE=/path/to/prepared/source`: source-level fixtures; no driver loading.
- `tests/container-dynamic-build.sh`: prepare packages and compile all five modules in a disposable container. Supply `TARGET_KERNEL`, `TARGET_HEADERS`, and `SOURCE_ARCHIVE`; `DRIVER_VERSION` is optional and otherwise comes from the registry default. Provider and firmware metadata comes from `supported-drivers.json`. Mount the checkout at `/source`, an empty output directory at `/out`, and the target headers/build dependencies. No installation or GPU access is required.
- `tests/check_debs.py DRIVER.deb TOOLS.deb`: inspect package payloads, dual-distribution provider names, pinned firmware alternatives, and maintainer scripts without installing them.
- `tests/container-apt-provider.sh`: optional APT ownership/replacement regression with synthetic DKMS fixtures; disposable containers only. Set `DISTRO=debian|ubuntu`, `DRIVER=<supported version>`, `DEB_PATH`, `TOOLS_PATH`, and `OUT`. It is not part of ordinary source checks.
- `tests/container-dkms-build.sh`: real DKMS build and install in a disposable container using the distribution's newest kernel headers. Set `DISTRO=debian|ubuntu`, `DRIVER=<supported version>`, `DEB_PATH`, and `OUT`. The firmware package is an exact-version fixture; APT, dpkg, `dh_dkms`, DKMS, and the kernel build are real. It requires all five modules to be compiled, signed, and installed and checks the module version and P2P marker. No module load or GPU access.
- `make check-gen2`: Gen2 behavior tests using synthetic PCI paths; disposable root containers only.
- `tests/hardware/`: explicit GPU tests requiring a separate maintenance window; never run by source/package checks.

Historical container recipes tied to old delivery artifacts and fixed kernel ABIs have been removed. Build timestamps come from the selected registry profile; the Suite module-check version is rendered from Suite metadata. Patch context and test-fixture version literals are intentional, not independent configuration. File-ownership guards, target-ABI checks, and build-snapshot checks remain active.

## PCIe P2P measurements

Suite measurements were taken on 2026-11-08 and CUDA Samples v13.3 was retested on 2026-11-09 on **Debian 13**, kernel `6.12.115+deb13.1-amd64`, Suite 2.1.0 / NVIDIA 610.43.02, with two A100 PCIe 40 GB cards (64 GiB BAR1, PCIe Gen4 x16) and two modified 22 GB RTX 2080 Ti cards (256 MiB BAR1, PCIe Gen3 x16) behind PEX 88096. These are observations on this host, not guarantees for other cards or platforms.

The host was idle before testing. NVLink was temporarily disabled and dynamic BAR1 P2P enabled; A100 used full BAR1 and RTX used dynamic mappings. ACS and BAR sizes were not changed. After testing, default parameters and nvidia-persistenced were restored: Suite stayed loaded, NVLink enabled, dynamic BAR1 disabled. Cross-model A100↔2080 Ti CUDA P2P remains unsupported.

**The two latency measurements have different meanings.** NVIDIA [CUDA Samples v13.3 p2pBandwidthLatencyTest](https://github.com/NVIDIA/cuda-samples/blob/v13.3/cpp/5_Domain_Specific/p2pBandwidthLatencyTest/p2pBandwidthLatencyTest.cu) measures 100 queued 16-byte copies with CUDA Events and reports average GPU copy latency. Our latency test measures GPU-resident ping-pong RTT, dependent remote loads, and stores/system fences. RTT/2 is not a measured one-way delay.

| Test / metric | A100 pair | RTX 2080 Ti pair |
|---|---:|---:|
| CUDA Samples CE write bandwidth, GB/s | 19.54–19.55 | 13.16 |
| CUDA Samples bidirectional aggregate, GB/s | 38.22–39.00 | 25.90–25.91 |
| CUDA Samples CE read bandwidth, GB/s | 22.29–22.33 | 13.13 |
| CUDA Samples GPU write-copy latency, µs | 2.530 / 2.460 | 1.500 / 1.425 |
| CUDA Samples GPU read-copy latency, µs | 13.670 / 13.525 | 5.910 / 5.970 |
| Suite CE copy bandwidth, GB/s | 25.69 | 13.33 |
| Suite bidirectional CE aggregate, GB/s | 43.69 | 22.94 |
| Suite ping-pong RTT P50 / P95 / P99, µs | 2.402 / 2.930 / 2.998 | 1.676 / 2.064 / 2.125 |
| Suite dependent remote load P50 / P95 / P99, µs | 1.122 / 1.178 / 1.940 | 1.060 / 1.082 / 1.089 |
| Suite remote store + system fence P50 / P95 / P99, µs | 2.272 / 2.735 / 2.804 | 1.571 / 1.601 / 2.110 |
| Suite empty system fence P50 / P95 / P99, µs | 2.197 / 2.269 / 2.336 | 1.504 / 1.756 / 1.818 |

Samples v13.3 (commit `b7c5481c556c3fe98db060207ecaa41a4b9a9abc`) was built with CUDA toolkit 13.3.73 **without modifying its source**, using the default copy engine and `--numElems=8388608` (32 MiB). `--p2p_read` adds the read matrices; its bidirectional test is unchanged. Ten alternating pair rounds were run in each mode; the first two were discarded. Samples entries above are medians across eight runs per off-diagonal matrix cell; slash-separated copy latencies retain the two cells separately. A100 write bandwidth varied from **15.97 to 26.29 GB/s**, and bidirectional bandwidth from **31.89 to 51.53 GB/s**; RTX ranges were 13.16–13.17 and 25.89–25.92 GB/s. No clocks were locked. Samples uses five transfers per batch and warns that GPU Boost affects results; its medians are not peak-throughput claims.

Suite bandwidth used 32 MiB × 64 transfers, measured in the preceding validation session: unidirectional CUDA Events around `cudaMemcpyAsync(cudaMemcpyDefault)`, and bidirectional host wall time including submission/synchronization. It is not a matched statistical comparison with Samples, whose queued execution is gated by a delay kernel and timed with GPU events. Both tests confirmed P2P access; the sample's disabled-P2P and diagonal matrices are excluded from the table.

Suite latency used 24 rounds with alternating pair order, 200 ms warmup per GPU per pair phase, and both initiators. The first two rounds and first 128 of 2048 operations per direction were discarded, leaving 84,480 samples per pair/metric. `clock64()` samples were calibrated with each kernel's aggregate `clock64`/`globaltimer` ratio; direct per-operation `globaltimer` timing was rejected because A100 showed approximately 1.024 µs quantization. Timings include instrumentation overhead (median approximately 32 ns on A100 and 24 ns on RTX). Read-chain and write-result checks and normal cleanup without cudaDeviceReset passed.

During RTT measurement the effective SM clock was about 1410 MHz on A100 and a median 1874 MHz on RTX (1830–1905 MHz). The approximately 0.727 µs RTT gap tracks the approximately 0.693 µs empty-system-fence gap much more closely than the approximately 0.063 µs remote-load gap. This supports GPU-side synchronization and clock differences as major contributors; it does not isolate architecture, mapping mode, or physical wire latency. These operations overlap and their times cannot simply be added. Store-issue-only timings were close to timer overhead and do not establish remote arrival time.

The [hardware test guide](https://github.com/ir1ka/nvidia-open-suite/blob/main/tests/hardware/README.md) documents compilation and reproduction. Our programs and analysis scripts under `tests/hardware/` are **Git/source-only: neither the DKMS deb nor the tools deb includes them**. CUDA Samples sources/binaries and raw experiment logs are not vendored or packaged. No benchmark runs automatically during installation or ordinary source tests.

## Dependencies and attribution

- Required upstream: [amoghmunikote/cmpunlocker](https://github.com/amoghmunikote/cmpunlocker), pinned commit `2c7e2ecd7944e791fec040d2680036beb4a9327b`, GPL v2, in `vendor/cmpunlocker`. Suite uses its preparation script, all 14 patches, constants, and Gen2 behavior, adding prepare-only adaptation in a working copy before Suite patches. Its installer, GRUB modifications, and passthrough deployment are not run. No separate cmpunlocker deb is required. Original LICENSE and CREDITS files are preserved.
- Driver source: [NVIDIA/open-gpu-kernel-modules](https://github.com/NVIDIA/open-gpu-kernel-modules), 610.43.02, 620.70.06 and 620.70.10. The release version is recorded in `supported-drivers.json`; the official GitHub URL is derived from that version; licensing is preserved in `licenses/NVIDIA-COPYING` and individual source files.
- Dynamic mapping reference: [Duanyll/open-gpu-kernel-modules](https://github.com/Duanyll/open-gpu-kernel-modules/tree/8edb5f6c36f39a45cb6df0b8ac19bd42ece80235). Suite references its allocation-relative encoder/call-site approach, with rewritten window management and guards; it is not a runtime dependency. Upstream COPYING retains NVIDIA's MIT/GPLv2 terms.

This is not an official NVIDIA or cmpunlocker distribution. Suite integration code is GPL v2; upstream files retain their original licenses and attribution. Bundled upstream material is retained for verification and reproducibility, not as this project's development history.

## Contact and maintenance

Maintainer: IriKa Qiu ([ir1ka](https://github.com/ir1ka)). Use [Issues](https://github.com/ir1ka/nvidia-open-suite/issues) for reports and discussion, and [Pull Requests](https://github.com/ir1ka/nvidia-open-suite/pulls) for improvements. Request a private channel before sharing security-sensitive details; do not post exploit details or keys in public issues.
