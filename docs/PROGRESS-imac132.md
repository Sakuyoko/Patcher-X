# Progress: iMac13,2 (27-inch, Late 2012)

What this fork adds for the 27-inch iMac, and what is open. The image is the MacBookPro9,2's (see [progress.md](progress.md))
plus this model's own files; nothing here changes the 9,2 or the 9,1 image.

The machine: iMac13,2, board `Mac-FC02E91DDD3FA6A4`, 2560×1440 panel, 8 GB, 1 TB 3.5-inch SATA HDD, Ivy Bridge
(stock i5-3470S or i7-3770), Intel HD Graphics 4000 (0x0166) and an NVIDIA Kepler (OCLP's rows: GK107-class, 0x0fd5
family) behind Apple's GMUX. No battery, trackpad or keyboard backlight; three USB 3 ports, SD, Gigabit Ethernet,
Thunderbolt. Apple's last supported release for it is Catalina.

**Nothing in this document was measured on an iMac13,2.** Everything under "What the research established" is read
from OCLP's own data (3.0.0-rc.5, commit `e2107e05d9ce574e9ac3fd8b223e20a2edb7ba53`) or from this model's published
spec; nothing is a reading off this Mac.

## What is in the tree

| Piece | Where | State |
|---|---|---|
| The target: model, board, facts, EFI settings, `platform_data` | `pipeline/targets/imac132.json` | done; hardware record **unmeasured**, see below |
| OCLP's ten patch sets for this Mac, on their donors | `tools/oclp-hardware/profiles/imac132.json` | done |
| Pack `imac132`: what is this model's alone | `packs/imac132.json` | done, `proven_on: []` |
| GMUX overrides (AppleGraphicsDevicePolicy, AGPM) | `patches/opencore-imac132` | done, **validated: no**; see the assumption below |
| Profile, set and assembly of the iMac image | `pipeline/profiles/imac132-beta-v0.0.1.json`, `pipeline/sets/imac132-beta-v0.0.1.txt`, `pipeline/assemblies/imac132-26B131-beta-v0.0.1.json` | done, plans clean (31 recipes, 0 refused on 26B131/25G342) |
| Model gates (Sidecar, AirPlay to Mac, Continuity Camera) | — | **not in the set**: iMac13,2 is not on 27.x's unsupported-model lists, and no 26B131 cache harvested here carries its sites |

## What the research established

- **OCLP's own selection for this model is the same ten patch sets as the 9,1**: `Metal 3802 Common`,
  `Metal 3802 .metallibs Tahoe`, `Big Sur GVA`, `Monterey OpenCL`, `Big Sur OpenCL`, `Tahoe Graphics`,
  `Intel Ivy Bridge`, `Nvidia Kepler`, `Modern Wireless Common`, `Modern Audio`. iMac13,2 is in OCLP's
  `SupportedSMBIOS`, `ModernGPU`, `DualGPUPatch`, `IntelNvidiaDRM` and `AGDPSupport`; it is **not** in
  `NoAGPMSupport`. The Kepler set is why the recorded profile matters: this tree's `tools/hao/data/detect-rules.json`
  has no NVIDIA rule, so device rules alone would select no Kepler set at all for this Mac.
- **GMUX tables: AGDP and AGPM have a row for this model, AppleMuxControl does not.**
  `ConfigMap["iMac13,2"] = "none"` in OCLP's `AppleGraphicsDevicePolicy` payload; `Machines["iMac13,2"]` in
  `AppleGraphicsPowerManagement` carries `GFX0` (control-id 17), `IGPU` (16) and `Vendor10deDevice0fe0/11a2/11a3`;
  OCLP's `AppleMuxControl` `ConfigMap` keys are `04XX,06XX,07XX,08XX,0AXX,0BXX` and `MacBookPro9,1` only.
  `efi_builder/graphics_audio.py:421-428` adds AMC for `MacBookPro9,1` alone, `:439` AGDP for `AGDPSupport`, `:436`
  AGPM for every model outside `NoAGPMSupport`. So this fork ports **two** overrides for this Mac, not three, and a
  test holds that (it reads the payload plist when `HAO_OCLP_PAYLOADS` names a checkout).
- **Why the recipe exists at all**: `_spoof_handling` returns at its first line when `serial_settings` is `None`, and
  this image builds OCLP's OpenCore configuration at exactly those settings, through this tree's own
  `pipeline/stages/build-efi.py`. Without `opencore-imac132` an iMac13,2 image carries neither override.
- **What is *not* a kext for this model**: OCLP's `DualGPUPatch` and `IntelNvidiaDRM` entries are OpenCore
  **DeviceProperties** (`GFX0`: `agdpmod = vit9696`, and `shikigva = 256`), which belong to the OpenCore layer. This
  recipe does not carry them.
- **Wireless**: OCLP's `smbios_data` gives iMac13,2 `AirPortBrcm4360` (a BCM94331-class 0x4331 card), the Modern
  Wireless path with `AirportBrcmFixup`'s `AirPortBrcmNIC_Injector`, and
  `efi_builder/networking/wireless.py` places iMac13,1/iMac13,2 at `PciRoot(0x0)/Pci(0x1c,0x3)/Pci(0x0,0x0)` — **RP03**,
  not the 9,1's RP02. The target records that path. Which card Apple actually fitted to this model is not recorded
  here: 0x4331 is OCLP's classification.
- **Firmware/CPU**: `FirmwareFeatures 0xE00DE137`; Ivy Bridge, so no AVX2, as on the 9,1; stock storage is OCLP's
  `SATA 3.5` + `mSATA`.

## What is open

Listed as NEEDS VALIDATION, in the order a first boot settles them:

1. **The target's hardware record is not a reading.** `pipeline/targets/imac132.json`'
   `oclp_hardware_profile.sources` says so for `cpu.name/flags/leafs` (the Ivy Bridge generation's set, an i7-3770,
   not this machine's `sysctl`) and `pci` (absent on purpose rather than copied from the 9,1). Replace both with
   `ioreg -p IODeviceTree -a` and `sysctl machdep.cpu` from an actual iMac13,2. The target's `esp` is likewise a name
   for a handover file that no build has produced.
2. **Whether the two drivers are in the image.** The overrides attach to `AppleGraphicsDevicePolicy` (inside
   `AppleGraphicsControl.kext/Contents/PlugIns`) and `AGPMController` (inside `IOPlatformPluginFamily.kext`). Whether
   a Darwin 27 image still ships them is not recorded anywhere in this repository; the 26B131 inventory is a rebuild
   *source* inventory and lists no bundles. So `apply.sh` asks the image: with `$SYS` in hand
   `gmux_overrides.py` leaves out, and names, every override whose driver bundle is absent. If both are gone the
   missing piece is the drivers — OCLP's `Legacy GMUX` patch set, a new recipe rather than a change to this one.
3. **The two overrides load, and this model's rows are the ones in use.** `ioreg -rn AGPM -l` and
   `ioreg -l | grep -A3 '"IOClass" = "AppleGraphicsDevicePolicy"'`: `Machines` with `iMac13,2`, `ConfigMap` with
   `iMac13,2` → `none`. This is the only thing `opencore-imac132` claims.
4. **Which GPU drives the 2560×1440 panel** — at boot, with an external display attached, and after wake. With no
   AMC row for this model, the mux behaves as AGDP's `none` leaves it; whether that is enough on this machine is an
   observation, not a claim. The 9,1 needed a mux configuration (`Config4`, one Intel frame buffer against four
   NVIDIA ones); this Mac has no such row to restore.
5. **Whether `agdpmod = vit9696` is needed.** OCLP sets it for this model as a DeviceProperty; this recipe does not
   add it, and the OpenCore layer's config is where such a change belongs. If the panel comes up black, that property
   is the first thing to try, and adding it there is a change to the OpenCore recipe, not this one.
6. **Wi-Fi on this chassis.** The path (RP03) is OCLP's, but the card's model is OCLP's classification; a first boot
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

`release_problems('imac132-beta-v0.0.1', gate=True)` lists four recipes as unvalidated without an owner waiver
(`golden-gate-hello`, `golden-gate-live-text-shared`, `golden-gate-user-template`, and `opencore-imac132` itself);
with `gate=False` the list is empty. No waiver was added: the gate is right that nothing here is proven.

## Revisions

- r1 2026-12-01 New: the iMac13,2 target, its ten OCLP patch sets, its pack, and the two GMUX overrides OCLP's own
  tables have rows for. Every claim is read from OCLP's data or this model's spec; none is measured on the machine.
