# Progress: MacBookPro9,1 (15-inch, Mid 2012)

What this fork adds for the 15-inch MacBook Pro, what it inherited unchanged, and what is open. The image is the
MacBookPro9,2's (see [progress.md](progress.md)) plus this model's own files; nothing here changes the 9,2 image.

The machine: MacBookPro9,1, board `Mac-4B7AC7E43945597E`, Core i7-3615QM, 16 GB (two 8 GB SO-DIMMs), 512 GB SATA SSD,
Intel HD Graphics 4000 (0x0166) and NVIDIA GeForce GT 650M (0x0fd5, Kepler GK107) behind Apple's GMUX, BCM4331 Wi-Fi.

## What is in the tree

| Piece | Where | State |
|---|---|---|
| The target: model, board, 28 PCI devices, CPU flags, ESP and EFI settings | `pipeline/targets/mbp91.json` | done |
| OCLP's ten patch sets for this Mac, 38 files on their donors | `tools/oclp-hardware/profiles/mbp91.json` | done |
| Pack `mbp91`: what is this model's alone | `packs/mbp91.json` | done |
| GMUX overrides (AppleMuxControl, AppleGraphicsDevicePolicy, AGPM) | `patches/opencore-mbp91` | done, **validated: no**; see the assumption below |
| Model gates (Sidecar, AirPlay to Mac, Continuity Camera) | `patches/golden-gate-model-gates-mbp91` | declared; sites wait for a 9,1 cache |
| Profile, set and assembly of the 9,1 image | `pipeline/profiles/mbp91-beta-v0.0.1.json`, `pipeline/sets/mbp91-beta-v0.0.1.txt`, `pipeline/assemblies/mbp91-26B131-beta-v0.0.1.json` | done, plans clean |

## What the research established

- **OCLP selects ten patch sets for this Mac, the 9,2's nine plus `Nvidia Kepler`**: the GeForce, NVDAGK100Hal,
  NVDAResman and NVDAStartup kexts and the GeForce GL/MTL/VA/AIR bundles from Catalina (12.0 Beta 6 / 11.0 Beta 3),
  plus ImageIO, CMPhoto and GPUCompiler from the donor. The HD 4000 side is the same `Intel Ivy Bridge` set.
- **The 9,1 and 9,2 OpenCore configs differ in five keys**, from OCLP's own `BuildOpenCore` for both models at the same
  settings: `#Revision/Original-Model`, `#Revision/Spoofed-Model`, `OCLP-Model`, `PlatformInfo/DataHub/BoardProduct`
  and **`revblock`: `gmux,media` against `media`**. OCLP's `efi_builder/misc.py` appends `gmux` for MacBookPro6,x, 9,1
  and 10,1 only: RestrictEvents' GMUX block, for machines whose panel switches between two GPUs.
- **The three drivers: the image is asked, not assumed.** The overrides attach to `AppleMuxControl`,
  `AppleGraphicsDevicePolicy` and `AGPMController` in Apple's own kexts (`AppleGraphicsControl.kext/Contents/PlugIns`
  for the first two, `IOPlatformPluginFamily.kext/Contents/PlugIns` for AGPM). Whether a Darwin 27 image still ships
  them **is not recorded anywhere in this repository**, and one entry of it looked as if it were: the 26B131 inventory
  (`pipeline/cache-rebuild/26B131-inputs.json`) is the rebuild's *source* inventory, and the 10 of its 2855 entries
  under `/System/Library/Extensions/` are the kexts' loose executables (`AGDCDiagnose`, `DisplayDiagnose`,
  `mpxdiagnose`, `iogdiagnose`, …), not the bundles — it lists no `Info.plist` and no `MacOS/` binary of any driver, so
  it can neither show the three present nor show them gone. So `apply.sh` asks the image: with `$SYS` (the mounted
  System volume) in hand, `gmux_overrides.py` checks each driver bundle and **leaves out, and names, every override
  whose driver is not there** — a codeless kext that matches no class would load, attach to nothing, and make the patch
  log claim a table nobody reads. Without `$SYS` it installs all three as before and claims nothing either way. If the
  drivers are absent the missing piece is the drivers, which is a new recipe rather than a change to this one: OCLP's
  `Legacy GMUX` patch set already carries `AppleMuxControl.kext` (10.12.6), and the more complete source is the same
  Apple kext from the 10.13.6 donor the Kepler set draws on. `kextstat` on the first boot still settles what the image
  was built with; the install no longer guesses at it.
- **OCLP's GMUX plists carry this model's rows.** `ConfigMap["MacBookPro9,1"]` is
  `Config4` in AppleMuxControl and `none` in AppleGraphicsDevicePolicy, and `Machines["MacBookPro9,1"]` in AGPM has
  both GPUs. OCLP builds the ESP kexts for them in `efi_builder/graphics_audio.py::_spoof_handling`, whose first line
  returns when `serial_settings` is `None` — and this image builds OCLP's config at exactly those settings, with a
  `build-efi.py` of its own that never runs that code. So without `opencore-mbp91` a 9,1 image has none of the three,
  and the drivers — if they are present — fall back to their `Default` entries, which are not this Mac: AppleMuxControl's
  `Default` is `NVDATesla,NVDA`, the 2012 pre-Kepler configuration, against this model's `Config4`
  (`FBDriver0 AppleIntelFramebuffer`, one frame buffer; `FBDriver1 NVDA`, four; `Policy 48`; `EnergySavingPolicy 1`).
- **The GMUX rows are the whole reason this fork has a package of its own.** They are OCLP's data, byte for byte, in
  `patches/opencore-mbp91/src/gmux/*.json`, rebuilt into codeless kexts at install time with our own identifiers.
- **The model-gates edit is model-neutral already** (`golden-gate-userspace`'s `src/model_gates.py` reads the target's
  `platform_data`), so the 9,1 needs only its declaration and its own rename (added to the target as `NacBookPro9,1`).
- **Wireless: the image is already the right one, and the injector is the reason.** The stock 9,1 card is a BCM4331
  (0x4331, BCM94331). OCLP's detection files 0x4331 under `AirPortBrcm4360` (its `pci_data.broadcom_ids`), which puts
  the card on the Modern Wireless path, not the Legacy one: `efi_builder/networking/wireless.py` enables
  `IOSkywalkFamily.kext`, `IO80211FamilyLegacy.kext` (its `AirPortBrcmNIC.kext` plug-in enabled),
  `AirPortBrcmNIC-Tahoe.kext` and — through `_wifi_fake_id` — `AirportBrcmFixup.kext` with its
  `AirPortBrcmNIC_Injector.kext`. That last one is what makes an 0x4331 work: `AirPortBrcmNIC` in both
  `IO80211FamilyLegacy` and the Tahoe build matches `pci14e4,43ba/43a3/43a0` only, while the injector's `IONameMatch`
  lists `pci14e4,4331`. Remove the injector and the card has no driver personality; keep it and the stack is OCLP's
  supported one. The 9,2-taken set carries all five ('Modern Wireless Common' + `golden-gate-wifi-compat`), and the
  target now records the card it was built for (`platform_data.wireless`, 0x4331). A card swapped for a BCM43602
  (0x43ba) needs no injector and would take `AirPortBrcmNIC` directly; the target's `wireless.note` says so.

## What is open

Listed as NEEDS VALIDATION, in the order a first boot settles them:

1. **Whether the three drivers are in the image.** The install now answers this for the overrides it writes (an
   override whose driver bundle is absent from `$SYS` is left out and named in the patch log), so the patch log is the
   first place to look; `kextstat | grep -i -e MuxControl -e DevicePolicy -e AGPM` on the first boot confirms it for
   what actually loaded. Any override left out means the fix is the drivers (the `Legacy GMUX` port, or the 10.13.6
   `AppleGraphicsControl.kext` from a donor), a new recipe rather than a change to this one.
2. **The three overrides load and this model's rows are the ones in use.** `ioreg -rn AppleMuxControl -l`,
   `ioreg -rn AGPM -l`, `ioreg -l | grep -A3 AppleGraphicsDevicePolicy`: `ConfigMap` with `MacBookPro9,1`, `Config4`'s
   fields under it, `Machines` with both GPUs. This is the only thing `opencore-mbp91` claims.
3. **Which GPU drives the panel**, at boot, after a switch forced by an external display, and after wake. The GT 650M
   has no Darwin 27 driver of its own beyond OCLP's Kepler set, and WindowServer on this model may stay on the HD 4000;
   the mux configuration still has to match the hardware the firmware left active.
4. **Sleep and wake across the mux**: lid close and open, sleep with an external display attached, and the
   post-wake GPU state AGPM's 14 P-states govern.
5. **Wi-Fi on this chassis**: the card's location is *not* open — the target's PCI inventory has `ARPT`
   (0x14e4:0x4331) at `PciRoot(0x0)/Pci(0x1c,0x1)/Pci(0x0,0x0)` under `RP02`, which is exactly the path OCLP's build
   assumes, and a test holds the two together. What a first boot still settles is the radio: the antenna configuration
   of the 15-inch differs from the 13-inch's, and the 3-stream 2012 layout has to work with the injected personality.
   What to check on the first boot: `system_profiler SPAirPortDataType` shows `AirPort_BrcmNIC` with
   `pci14e4,4331`, Wi-Fi joins from Setup Assistant, and a remembered network comes back after reboot. If the card
   is absent from the list, the injector is the first suspect (`ioreg -l | grep -i -e Injector -e BrcmNIC`).
6. **The model gates' sites on a 9,1 cache**: the declared bytes are the 9,2's until a 26B131 x86_64 cache from this
   Mac is harvested; the planner refuses a cache whose sites are not the model's, so a wrong-site build cannot install.
7. **The Thunderbolt display path** (`AppleThunderboltNHI` over the 9,1's own Thunderbolt controller) and HDMI audio
   through the 650M (HDAU, 0x0e1b), neither of which the 13-inch has.
8. **Everything else the 9,2 image claims** (see [progress.md](progress.md)) is inherited unmeasured on this model:
   startup time, Live Text, AirDrop, USB 3, SD, App Store.

## Assembly and build

```sh
python3 -I pipeline/patches.py packs pipeline/targets/mbp91.json
python3 -I pipeline/patches.py plan pipeline/sets/mbp91-beta-v0.0.1.txt pipeline/targets/mbp91.json 26B131/25G342 --packs auto
```

The assembly is `pipeline/assemblies/mbp91-26B131-beta-v0.0.1.json`: macOS 27.2.1 (26B131) on the 25G342 donor, the
OCLP hardware overlay from `tools/oclp-hardware/profiles/mbp91.json`, the cache rebuilt on the Mac during
installation. Installation is the same as [install.md](install.md); the Mac has to be told it is a 9,1, which the
target's OpenCore config does (`OCLP-Model`, `#Revision`).
