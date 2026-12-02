# Progress: iMac13,2 (27-inch, Late 2012)

What this fork adds for the 27-inch iMac, and what is open. The image is the MacBookPro9,2's (see [progress.md](progress.md))
plus this model's own pack; nothing here changes the 9,2 or the 9,1 image.

The machine: iMac13,2 (A1419, EMC 2546), board `Mac-FC02E91DDD3FA6A4`, 2560×1440 panel, 8 GB, 1 TB 3.5-inch SATA HDD,
Ivy Bridge CPU (stock i5-3470S / i5-3470 / i7-3770), and **one display GPU: an NVIDIA Kepler** — GeForce GTX 660M
(0x0fe0) in the 2.9 GHz configuration, GTX 675MX (0x11a2) in the 3.2 GHz one, or the 680MX (0x11a3) build-to-order.
Four USB 3 ports, SD, Gigabit Ethernet, Thunderbolt, FaceTime HD camera. Apple's last supported release is Catalina.

**Nothing in this document was measured on an iMac13,2.** Everything under "What the research established" is read
from OCLP's own data (3.0.0-rc.5, commit `e2107e05d9ce574e9ac3fd8b223e20a2edb7ba53`), from Apple's published
specification for this model, or from NVIDIA's device table; nothing is a reading off this Mac.

## The correction that shapes this target

This model was first modelled on the MacBookPro9,1's pattern — two GPUs behind Apple's GMUX, with GMUX override
recipes. **That is wrong for iMac13,2.** Apple's specifications for the 27-inch Late 2012 iMac list no Intel graphics
at all: the panel is driven by the NVIDIA card (GTX 660M/675MX/680MX), and the HD 4000 in the CPU is an iGPU with no
display output. There is no GMUX and no mux switching on this machine.

OCLP's own data agrees, once read for what it says:

- `revblock=gmux` is appended for `MacBookPro6,1`, `MacBookPro6,2`, `MacBookPro9,1` and `MacBookPro10,1` only
  (`efi_builder/misc.py`); iMac13,2 does not get it.
- The `DualGPUPatch` entry for this model is a **DeviceProperties** step, not a kext
  (`efi_builder/graphics_audio.py`, "Adding dual GPU patch"): it resolves `GFX0`'s path and adds `agdpmod = vit9696`
  (and `shikigva = 256` under `IntelNvidiaDRM`). Nothing in it is a mux table.
- OCLP's `AppleMuxControl` payload has no iMac13,2 row at all (its `ConfigMap` keys are `04XX,06XX,07XX,08XX,0AXX,0BXX`
  and `MacBookPro9,1`), and it ships that override for `MacBookPro9,1` alone.
- The `AGPM` row OCLP ships for iMac13,2 lists exactly this model's GPUs — `Vendor10deDevice0fe0` (GTX 660M),
  `Vendor10deDevice11a2` (GTX 675MX), `Vendor10deDevice11a3` (GTX 680MX) — beside `GFX0` and `IGPU`, which is a
  single-NVIDIA-machine power table, not a two-GPU switch's.

So this target carries **no GMUX recipe and no mux override**. A recipe built on the 9,1's shape would have installed
a codeless kext that matches a provider the machine does not have.

## What is in the tree

| Piece | Where | State |
|---|---|---|
| The target: model, board, facts, EFI settings, `platform_data` | `pipeline/targets/imac132.json` | done; hardware record **unmeasured**, see below |
| OCLP's ten patch sets for this Mac, on their donors | `tools/oclp-hardware/profiles/imac132.json` | done |
| Pack `imac132`: what is this model's alone | `packs/imac132.json` | done, `proven_on: []` |
| Profile, set and assembly of the iMac image | `pipeline/profiles/imac132-beta-v0.0.1.json`, `pipeline/sets/imac132-beta-v0.0.1.txt`, `pipeline/assemblies/imac132-26B131-beta-v0.0.1.json` | done, plans clean (30 recipes, 0 refused on 26B131/25G342) |
| GMUX / mux overrides | — | **not applicable**: one display GPU, no switch |
| Model gates (Sidecar, AirPlay to Mac, Continuity Camera) | — | **not in the set**: iMac13,2 is not on 27.x's unsupported-model lists, and no 26B131 cache harvested here carries its sites |

## What the research established

- **OCLP's own selection for this model is the same ten patch sets as the 9,1**: `Metal 3802 Common`,
  `Metal 3802 .metallibs Tahoe`, `Big Sur GVA`, `Monterey OpenCL`, `Big Sur OpenCL`, `Tahoe Graphics`,
  `Intel Ivy Bridge`, `Nvidia Kepler`, `Modern Wireless Common`, `Modern Audio`. iMac13,2 is in OCLP's
  `SupportedSMBIOS`, `ModernGPU`, `DualGPUPatch`, `IntelNvidiaDRM` and `AGDPSupport`; it is **not** in
  `NoAGPMSupport`. The Kepler set is why the recorded profile matters: this tree's `tools/hao/data/detect-rules.json`
  has no NVIDIA rule, so device rules alone would select no Kepler set at all for this Mac.
- **The panel is the NVIDIA card's, so the Kepler set is not optional here.** The HD 4000 is an iGPU: with no GMUX
  there is no second path to the display, and the drivers for the card that actually drives 2560×1440 are the
  `Nvidia Kepler` set from Catalina.
- **`Intel Ivy Bridge` still applies**, for the iGPU-side work (QuickSync/VideoProc and the userspace parts), even
  though no display hangs off it.
- **Wireless**: OCLP's `smbios_data` gives iMac13,2 `AirPortBrcm4360` (a BCM94331-class 0x4331 card), the Modern
  Wireless path with `AirportBrcmFixup`'s `AirPortBrcmNIC_Injector`, and
  `efi_builder/networking/wireless.py` places iMac13,1/iMac13,2 at `PciRoot(0x0)/Pci(0x1c,0x3)/Pci(0x0,0x0)` — **RP03**,
  not the 9,1's RP02. The target records that path.
- **Firmware/CPU**: `FirmwareFeatures 0xE00DE137`; Ivy Bridge, so no AVX2, as on the 9,1; stock storage is OCLP's
  `SATA 3.5` + `mSATA`; four RAM slots, 8 GB installed, 32 GB maximum.

## What is open

Listed as NEEDS VALIDATION, in the order a first boot settles them:

1. **The target's hardware record is not a reading.** `pipeline/targets/imac132.json`'
   `oclp_hardware_profile.sources` says so for `cpu.name/flags/leafs` (the Ivy Bridge generation's set, an i7-3770,
   not this machine's `sysctl`) and `pci` (the 9,1's 28 devices, not an iMac's — in particular the Kepler card's
   device id `0x0fd5` is the 9,1's GT 650M, where this model shipped `0x0fe0` / `0x11a2` / `0x11a3`). The PCI map is
   only a placeholder for the OCLP hardware profile (the patch sets come from `oclp_patch_sets_record`, which is
   OCLP's own selection), but a probe would read a Kepler device id this profile does not claim. Replace both with
   `ioreg -p IODeviceTree -a` and `sysctl machdep.cpu` from the actual machine. The target's `esp` is
   likewise a name for a handover file that no build has produced.
2. **Whether the Kepler drivers reach WindowServer at all.** This is the whole question for this model: one GPU, no
   fallback, and the only drivers are OCLP's `Nvidia Kepler` set (Catalina-era GeForce/NVDAResman/NVDAGK100Hal/
   NVDAStartup plus the GL/MTL/VA/AIR bundles and the donor's ImageIO/CMPhoto/GPUCompiler). The 9,1 has the same set
   and has never booted on it either, so this target inherits that uncertainty rather than adding evidence to it.
   First checks: `kextstat | grep -i -e GeForce -e NVDA`, and whether WindowServer comes up.
3. **Whether `agdpmod = vit9696` is needed on `GFX0`.** OCLP sets it for this model as a DeviceProperty for exactly
   the reason a single-NVIDIA Mac needs it (the board-id does not match a stock graphics policy). This target does
   not add it: DeviceProperties belong to the OpenCore layer's config, and the property should be added there against
   a first boot's evidence, not pre-emptively. A black panel with a live system is the symptom that asks for it.
4. **`shikigva = 256` / `IntelNvidiaDRM`.** OCLP offers it (DRM playback priority over Intel QuickSync) only when
   `drm_support` is on. Same layering: a config decision for the OpenCore recipe, to be taken on evidence.
5. **The AGDP/AGPM tables for this model.** OCLP ships both (`ConfigMap["iMac13,2"] = "none"`, `Machines["iMac13,2"]`)
   with the override kexts behind `_spoof_handling`, which this image does not run. Whether this machine needs them
   at all — as opposed to only the `agdpmod` property — is what a first boot answers. If it does, the right shape is a
   recipe of its own, built on the 9,1's code but with this model's rows and **no** `AppleMuxControl`; the rows are
   already identified above, so nothing would have to be guessed.
6. **Wi-Fi on this chassis.** The path (RP03) is OCLP's, but the card model is OCLP's classification; a first boot
   checks `system_profiler SPAirPortDataType` for `AirPort_BrcmNIC` with `pci14e4,4331`, and if the card is absent
   from the list, the injector is the first suspect (`ioreg -l | grep -i -e Injector -e BrcmNIC`).
7. **Model gates are not attempted.** iMac13,2 does not appear in 27.x's unsupported-model lists for Sidecar, AirPlay
   to Mac or Continuity Camera, so this target's `platform_data.model_gates` is `{}` and no gates recipe is in the
   set. If a first boot shows one of the three refusing this Mac, the fix is a gates recipe of its own with sites
   harvested from this model's cache — not a copied 9,2 site, whose bytes disclose `MacBookPro9,2`.
8. **The 3.5-inch HDD / SATA path, the SD slot, USB 3, Thunderbolt and Ethernet** are inherited unmeasured from the
   9,2 image; [progress.md](progress.md) lists what that image itself still owes.
9. **Everything the 9,2 image claims** — startup time, Live Text, AirDrop, App Store — inherited unmeasured here.

## Assembly and build

```sh
python3 -I pipeline/patches.py packs pipeline/targets/imac132.json
python3 -I pipeline/patches.py plan pipeline/sets/imac132-beta-v0.0.1.txt pipeline/targets/imac132.json 26B131/25G342 --packs auto
```

The assembly is `pipeline/assemblies/imac132-26B131-beta-v0.0.1.json`: macOS 27.2.1 (26B131) on the 25G342 donor, the
OCLP hardware overlay from `tools/oclp-hardware/profiles/imac132.json`, the cache rebuilt on the Mac during
installation. Installation is the same as [install.md](install.md); the Mac has to be told it is an iMac13,2, which
the target's OpenCore config does (`OCLP-Model`, `#Revision`).

`release_problems('imac132-beta-v0.0.1', gate=True)` names the unvalidated recipes the release gate objects to; with
`gate=False` the list is empty. No waiver was added: the gate is right that nothing here is proven.

## Revisions

- r2 2026-12-01 **Corrected: this model has one display GPU and no GMUX.** The first revision modelled it on the
  MacBookPro9,1 (two GPUs behind a mux) and shipped `patches/opencore-imac132`, two GMUX overrides. Apple's
  specification for the 27-inch Late 2012 iMac has the panel on the NVIDIA card alone (GTX 660M/675MX/680MX), with
  the HD 4000 unwired and no mux; OCLP's own data agrees (`revblock=gmux` not for this model, `DualGPUPatch` a
  DeviceProperties step). The recipe is removed rather than left as a plausible-looking no-op, and what remains is the
  target, its ten patch sets and its pack.
- r1 2026-12-01 New: the iMac13,2 target, its ten OCLP patch sets and its pack.
