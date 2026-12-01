# opencore-mbp91

Gives the 15-inch MacBook Pro (MacBookPro9,1) its **GMUX** tables back in the image's OpenCore ESP, as three codeless
kexts of our own (pack `mbp91`). It runs after [opencore-mbp92](../opencore-mbp92/README.md) and just before
[hao-opencore](../hao-opencore/README.md), on the ESP that `pipeline/stages/build-efi.py` made from OCLP's model data.

## Why

The 9,1 is the only Mid-2012 MacBook Pro with two GPUs: Intel's HD 4000 and NVIDIA's GeForce GT 650M (a GK107
Kepler, device 0x0fd5). Apple's GMUX switches the panel between them under software control, and macOS does the
switching through three codeless kexts, each of which decides what to do for a machine from a table keyed by the
machine's model:

| Kext | Class | Table | This model's row |
|---|---|---|---|
| AppleMuxControl | `AppleMuxControl` | `ConfigMap` | `MacBookPro9,1` → `Config4` |
| AppleGraphicsDevicePolicy | `AppleGraphicsDevicePolicy` | `ConfigMap` | `MacBookPro9,1` → `none` |
| AppleGraphicsPowerManagement | `AGPM` | `Machines` | `MacBookPro9,1` → 14 P-states on GFX0, heuristic on IGPU |

When macOS dropped support for the model, the rows went with it; the drivers stayed. A Mac whose model matches no row
gets each driver's `Default` behaviour instead, which on a 2012 dual-GPU machine is not the same machine: the mux
configuration (one Intel frame buffer against four NVIDIA ones, `Policy 48`, `EnergySavingPolicy 1`) is Apple's
per-model choice, and AGPM without a machine row leaves the NVIDIA card at a fixed state.

OCLP installs the same three overrides (`AMC-Override.kext`, `AGDP-Override.kext`, `AGPM-Override.kext`), but not on
this model: `MacBookPro9,1` is in its `AGDPSupport` list, and it only reads `AGPM-Override` while spoofing an SMBIOS.
The image builds OCLP's OpenCore configuration with `serial_settings: None`, so on this Mac OCLP's build carries none
of the three.

## How it works

`apply.sh` runs `src/gmux_overrides.py install`, which for each override:

1. rebuilds the personality from `src/gmux/<name>.json`: OCLP's fixed keys for the class (`IOClass`, `IONameMatch`,
   `IOProviderClass`, `IOProbeScore`, `IOUserClientClass`, `IOResourceMatch`, `LionOS`, `Default`) plus this model's row
   under the table the class reads, plus, for AppleMuxControl, the fields of the configuration the row names
   (`Config4`, merged under their own names as OCLP's plist has them);
2. writes it as `EFI/OC/Kexts/<NAME>.kext/Contents/Info.plist` with **our** `CFBundleIdentifier` and
   `IOMatchCategory` (`com.hao.gmux.<NAME>`) and Apple's `CFBundleIdentifier` as the personality's, which is how
   OCLP's overrides are keyed too: the system's copy of the kext is what the personality belongs to, and Apple's file
   is never touched;
3. appends one `Kernel.Add` entry (`ExecutablePath` empty, the kext is codeless) unless it is already there, so a
   second run changes nothing.

The three kexts are the only files this recipe declares. The `Kernel.Add` entries it appends are configuration, and
`EFI/OC/config.plist` belongs to the OpenCore layer: `hao-opencore` rewrites it whole afterwards (and `opencore-mbp92`
declares no such entry either).

`AGDP-Override` is installed only when the ESP carries the NVIDIA driver
(`com.apple.nvidia.driver.NVDAResman` among its kexts): on an image without it the policy has nothing to switch. Every
left-out override is named in the build log. The model the rows are keyed by is the target's `platform_data`
(`"gmux": {"model": "MacBookPro9,1"}`), so an OS-layer recipe names no Mac: a target without it installs nothing.

The rows are OCLP's, copied from `payloads/Kexts/Plists` of OpenCore Legacy Patcher 3.0.0-rc.5 (upstream commit
`e2107e05d9ce574e9ac3fd8b223e20a2edb7ba53`), BSD 4-Clause; see [NOTICE.md](../../NOTICE.md). The NVIDIA graphics
drivers themselves are OCLP's `Nvidia Kepler` patch set, which `tools/oclp-hardware/profiles/mbp91.json` selects for
this target (ten patch sets instead of the 9,2's nine).

## What this does not claim

Nothing here was measured on a MacBookPro9,1. The overrides give the released drivers the tables they read on
supported hardware; whether Darwin 27's WindowServer and SkyLight actually change GPU through the GMUX, what happens
on sleep and wake across a switch, and the Thunderbolt display path are per-boot observations, listed as open in
[docs/PROGRESS-mbp91.md](../../docs/PROGRESS-mbp91.md).

## Verify

- `python3.14 -I -B -m unittest discover -s patches/opencore-mbp91/tests` rebuilds every plist from `src/gmux` and
  compares it with what `install` writes into a fixture ESP, checks idempotence, the NVIDIA-driver gate, and that each
  row is OCLP's (the pinned payload plists are read when the caller has them, by `--fixture`).
- The build log prints one line per override, or the reason it was left out.
- On the Mac: `ioreg -rn AppleMuxControl -l` and `ioreg -rn AGPM -l` show the personality loaded with this model's
  configuration; `ioreg -l | grep -A3 '"IOClass" = "AppleGraphicsDevicePolicy"'` the policy; then the observations in
  PROGRESS: which GPU drives the panel at boot, on an external display, on wake.

## Validation

NEEDS VALIDATION: new recipe. Nothing is installed on a Mac yet; the next MacBookPro9,1 boot is the first test
(`ioreg`, then the panel and the switch observations above).

## Revisions

- r1 2026-12-01 New: the MacBookPro9,1 target, its ten OCLP patch sets and its three GMUX overrides, from OCLP's own rows.
