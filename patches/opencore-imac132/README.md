# opencore-imac132

Gives the 27-inch iMac (iMac13,2) its **GMUX** tables back in the image's OpenCore ESP, as two codeless kexts of our
own (pack `imac132`). It runs after [opencore-mbp92](../opencore-mbp92/README.md) and just before
[hao-opencore](../hao-opencore/README.md), on the ESP that `pipeline/stages/build-efi.py` made from OCLP's model data.

## Why

The Late-2012 27-inch iMac is a dual-GPU desktop: Intel's HD 4000 (Ivy Bridge, 0x0166) and an NVIDIA Kepler
(GK107 class, 0x0fd5 in OCLP's table), driving a 2560×1440 panel through a GMUX. macOS switches between them through
codeless kexts whose behaviour for a machine comes from a table keyed by the machine's model:

| Kext | Class | Table | This model's row |
|---|---|---|---|
| AppleGraphicsDevicePolicy | `AppleGraphicsDevicePolicy` | `ConfigMap` | `iMac13,2` → `none` |
| AppleGraphicsPowerManagement | `AGPM` | `Machines` | `iMac13,2` → GFX0 (Kepler, `Vendor10deDevice0fe0/11a2/11a3`) and IGPU rows |
| AppleMuxControl | `AppleMuxControl` | `ConfigMap` | **none — OCLP has no iMac13,2 row** |

The drivers no longer meet this model — its SMBIOS is not one they accept — so each falls back to `Default`. For AGDP
that means Apple's default display-policy behaviour instead of the "no automatic activate/unload for this model"
row; for AGPM it means no machine row, which leaves both GPUs' power states unmanaged.

OCLP makes the same two overrides (`AGDP-Override.kext`, `AGPM-Override.kext`) in
`efi_builder/graphics_audio.py::_spoof_handling`: AGDP for the Macs in `AGDPSupport` (iMac13,2 is one), AGPM for every
model outside `NoAGPMSupport` (iMac13,2 is not in it). **That whole step is not in this fork's build**: this tree's
`pipeline/stages/build-efi.py` builds OCLP's OpenCore configuration itself, from its model data, so this recipe is the
only thing that puts the two overrides into an iMac13,2 image. The rows are OCLP's `payloads/Kexts/Plists`, unchanged.

**No AppleMuxControl override.** OCLP ships `AMC-Override.kext` for `MacBookPro9,1` alone (`graphics_audio.py:421-428`),
and its AMC `ConfigMap` holds only `04XX,06XX,07XX,08XX,0AXX,0BXX` and `MacBookPro9,1` — an iMac13,2 row does not exist
to copy, so an override here would carry a table the driver never looks this model up in. What the iMac's mux does with
AGDP's `none` row alone is an observation, not something this recipe asserts (see PROGRESS).

OCLP's two *device-property* fixes for this class of Mac (`DualGPUPatch`: `agdpmod: vit9696`; `IntelNvidiaDRM`:
`shikigva: 256`) are not this recipe's either: they are properties of the config, which the OpenCore layer owns.

## How it works

`apply.sh` runs `src/gmux_overrides.py install`, which for each override:

1. writes the personality **whole**, from `src/gmux/<name>.json`: every key OCLP's plist has, every other model's
   table, and this Mac's row where Apple's plist has it. Nothing is trimmed and nothing is invented — the tests compare
   it with OCLP's payload plist key by key when a checkout is on hand;
2. writes it as `EFI/OC/Kexts/<NAME>.kext/Contents/Info.plist` with **our** bundle `CFBundleIdentifier`
   (`com.hao.gmux.<NAME>`) and Apple's inside the personality, which is how OCLP's overrides are keyed too;
3. appends one `Kernel.Add` entry (`ExecutablePath` empty, the kext is codeless) unless it is already there, so a
   second run changes nothing.

The model the rows are keyed by is the target's `platform_data`
(`"gmux": {"model": "iMac13,2"}`), so an OS-layer recipe names no Mac: a target without it installs nothing, and a
target naming another Mac is refused rather than given rows that are not its own. `apply.sh` also passes `--system`
when `SYS` is set: both kexts attach to classes inside Apple's own kexts, so with the System volume in hand the
installer leaves out (and names) an override whose driver is missing rather than install a codeless kext that would
attach to nothing.

The rows are OCLP's, copied from `payloads/Kexts/Plists` of OpenCore Legacy Patcher 3.0.0-rc.5 (upstream commit
`e2107e05d9ce574e9ac3fd8b223e20a2edb7ba53`), BSD 4-Clause; see [NOTICE.md](../../NOTICE.md). The NVIDIA Kepler
graphics drivers themselves are OCLP's `Nvidia Kepler` patch set, which `tools/oclp-hardware/profiles/imac132.json`
selects for this target.

## What this does not claim

Nothing here was measured on an iMac13,2, and one thing in front of the ceremony is not established in this tree:
**that a Darwin 27 image still contains the two drivers at all** (`AppleGraphicsDevicePolicy.kext` inside
`AppleGraphicsControl.kext/Contents/PlugIns`, AGPM in `IOPlatformPluginFamily`). Apple dropped this machine's model,
and a kext with no model left is a candidate for removal; none of this tree's lists of the image's extensions is a
S/L/E inventory. If the drivers are gone, these two overrides load and attach to nothing: the evidence is
`kextstat | grep -i -e DevicePolicy -e AGPM` on the first boot, and if it comes back empty the missing piece is the
drivers themselves — OCLP's `Legacy GMUX` patch set. Both outcomes are written down in
[docs/PROGRESS-imac132.md](../../docs/PROGRESS-imac132.md).

Beyond that: which GPU drives the panel at boot and after a wake, whether the 2560×1440 panel comes up without the
`agdpmod: vit9696` property, and the Thunderbolt display path are per-boot observations, also listed there.

## Verify

- `python3.14 -I -B -m unittest discover -s patches/opencore-imac132/tests` rebuilds both plists from `src/gmux` and
  compares them with what `install` writes into a fixture ESP, checks idempotence, the driver gate, and that each row
  is OCLP's (the pinned payload plists are read when the caller has them, by `--fixture`).
- The build log prints one line per override, or the reason it was left out.
- On the Mac: `ioreg -rn AGPM -l` shows the personality loaded with this model's configuration;
  `ioreg -l | grep -A3 '"IOClass" = "AppleGraphicsDevicePolicy"'` the policy; then the observations in PROGRESS.

## Validation

NEEDS VALIDATION: new recipe. Nothing is installed on a Mac yet; the next iMac13,2 boot is the first test (`ioreg`,
then the panel and the GPU observations above). The target itself is an experiment: `packs/imac132.json` has
`proven_on: []`, and the recipe's own `patch.json` is `status: experiment, validated: false`.

## Revisions

- r1 2026-12-01 New: the iMac13,2 target, its ten OCLP patch sets and its two GMUX overrides (AGDP, AGPM — no
  AppleMuxControl, because OCLP's AMC table has no row for this model), from OCLP's own rows.
