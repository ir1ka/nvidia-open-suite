# Full BAR1 P2P patch for NVIDIA 620.70.06

Standalone component patch for the NVIDIA 620.70.06 open kernel modules.
620.70.06 is **not** a supported Suite driver profile: it is not listed in
`supported-drivers.json`, and `prepare`/`package` still accept only the listed
versions.

- Patch: `full-bar1-p2p-620.70.06.patch`
- Target source: `open-gpu-kernel-modules-620.70.06` (official release tag)
- Files changed: 12
- SHA256: `93338ca859b3635a8cae7f2db0951129d0277c010204be77e69d297ba41fd1bd`

Apply from the extracted source root:

```sh
patch --batch --fuzz=0 -p1 -i full-bar1-p2p-620.70.06.patch
```

Runtime policy is unchanged from the 610.43.02 patch. Both endpoints opt in and
NVLink keeps priority:

```conf
options nvidia NVreg_RegistryDwords="RMFullBar1P2P=1"
```

Do not set `RMForceP2PType`: it forces PCIe and suppresses NVLink globally.

## Adaptations for 620.70.06

1. The 610 `kernel-open/{common/inc/nv-proto.h,nvidia/nv-pci.c,nvidia/os-registry.c}`
   changes are not needed. 620 already parses per-device registry options for
   the GPU being probed (`nv_parse_per_device_option_string` takes the probing
   `nv_state_t`). Only the `MODULE_INFO(full_bar1_p2p, ...)` marker in
   `kernel-open/nvidia/nv.c` remains.
2. `struct IOVAMAPPING` moved from `g_io_vaspace_nvoc.h` to
   `g_mem_desc_nvoc.h`, and the reference patch's `pNext` link no longer exists.
   The host-only list links are inserted after `ListNode node`.
3. `OBJIOVASPACE` is still in `g_io_vaspace_nvoc.h`; the root-mapping list head
   is added after `mappingCount`.
4. 620 merges root and submapping teardown into `iovaspaceDestroyMapping_IMPL`,
   and that function no longer calls `memdescRemoveIommuMap` (610's
   `_iovaspaceDestroyRootMapping` did). The drain therefore calls
   `listRemove(&pMapping->pPhysMemDesc->iommuMappings, pMapping)` explicitly
   before `iovaspaceDestroyMapping()`. This is required: without it, destroying
   a mapping leaves a dangling node in the peer memdesc list.
5. HAL dispatch keeps the reference patch's semantics: in addition to the
   existing GH100+ branch, the static-BAR1 chip set from TU102 onward is routed
   to the `_FULLBAR1` wrappers using 620's masks (`0xfdf0ffe0` / `0x000060ff`).
   Actual enablement is still decided per GPU by `kbusFullBar1P2PEligible()`.
6. `kbusCreateP2PMapping_GP100` / `kbusRemoveP2PMapping_GP100` recognize
   `_PCIE_BAR1` and forward to the generic BAR1 HAL, matching the 610 patch.

## Validation

Environment: 4x A100 PCIe 80GB, AMD EPYC 7413, two Switchtec switches
(GPU0/1 behind root port 00:03.1, GPU2/3 behind 80:03.1), Ubuntu kernel
6.8.0-124-generic, AMD-Vi + ACS redirect + `iommu=pt`.

| Path | Transport | Performance rank | Atomics | 256 MiB copy |
| --- | --- | --- | --- | --- |
| GPU0<->1, GPU2<->3 | NVLink | 0 | yes | 278 GB/s |
| all 12 cross-pair directions | PCIe 4.0 x16 BAR1 | 1 | no | 25.6 GB/s one-way |
| cross-pair, bidirectional | PCIe 4.0 x16 BAR1 | 1 | no | 50.3 GB/s aggregate |

`nvidia-smi topo -p2p r/w` reports OK for the full 4x4 matrix, and
`nvidia-smi topo -m` still reports `NV12` within each pair. No new AER, DPC, or
Xid entries appeared during testing; the pre-existing Switchtec correctable AER
at boot remains.

## Scope and limitations

- The CMP unlock integration patch and `dynamic-bar1-p2p.patch` do not apply to
  620.70.06 as-is, and the component fixture tests in `tests/` target the 610
  source layout. This patch therefore ships without a Suite version profile or
  test coverage in this repository.
- Cross-pair atomics are intentionally unsupported (`nativeAtomics=0`); matching
  the reference patch.
- 620 no longer keeps the 610 `pChildren` submap list, so the drain cannot
  destroy submappings below a root mapping first. RM's static BAR1 allocation is
  a single full-aperture mapping and is unaffected; a root mapping with
  additional submappings should not be combined with this drain path.
