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

The drivers no longer meet this model — its SMBIOS is not one they accept — so each one falls back to its `Default`
behaviour, which on a 2012 dual-GPU machine is not the same machine: the mux
configuration (one Intel frame buffer against four NVIDIA ones, `Policy 48`, `EnergySavingPolicy 1`) is Apple's
per-model choice, and AGPM without a machine row leaves the NVIDIA card at a fixed state.

OCLP builds the same three overrides (`AMC-Override.kext`, `AGDP-Override.kext`, `AGPM-Override.kext`) in
`efi_builder/graphics_audio.py::_spoof_handling`, which is what its `AGDPSupport` list and `NoAGPMSupport` are for:
the display-policy override for the Macs in `AGDPSupport` (`MacBookPro9,1` among them), the power-table one for every
model outside `NoAGPMSupport`, and the mux one for `MacBookPro9,1` alone. All of it sits behind `_spoof_handling`'s first line: with
`serial_settings: None` OCLP adds none of the three. **And that whole step is not in this fork's build anyway**:
`pipeline/stages/build-efi.py` in this tree builds OCLP's OpenCore configuration itself, from its model data, and
`opencore-mbp92` adds only the 9,2's early Tahoe display and Ethernet kexts. So this recipe is the only thing that puts
the three overrides into a 9,1 image — not a correction of OCLP but the same port it makes, done here because this
tree's build path never runs the code that makes it. The rows are OCLP's `payloads/Kexts/Plists`, unchanged.

## How it works

`apply.sh` runs `src/gmux_overrides.py install`, which for each override:

1. writes the personality **whole**, from `src/gmux/<name>.json`: every key OCLP's plist has, every other model's
   table, and this Mac's row where Apple's plist has it. Nothing is trimmed and nothing is invented — the tests compare
   it with OCLP's payload plist key by key when a checkout is on hand. That matters because the keys that decide whether
   our personality matches at all (`IOClass`, `IONameMatch`, `IOProviderClass`, `IOProbeScore`) and the ones the
   driver's class match is made by (`IOMatchCategory`) must be Apple's, not ours;
2. writes it as `EFI/OC/Kexts/<NAME>.kext/Contents/Info.plist` with **our** bundle `CFBundleIdentifier`
   (`com.hao.gmux.<NAME>`) and Apple's inside the personality, which is how OCLP's overrides are keyed too: the
   personality belongs to a kext the system owns, and Apple's file is never touched;
3. appends one `Kernel.Add` entry (`ExecutablePath` empty, the kext is codeless) unless it is already there, so a
   second run changes nothing.

The three kexts are the only files this recipe declares. The `Kernel.Add` entries it appends are configuration, and
`EFI/OC/config.plist` belongs to the OpenCore layer: `hao-opencore` rewrites it whole afterwards (and `opencore-mbp92`
declares no such entry either).

All three go in together: OCLP adds the same three for this model, and none of them depends on the ESP carrying a
NVIDIA kext (the drivers they name are Apple's and OCLP's System kexts). The model the rows are keyed by is the
target's `platform_data` (`"gmux": {"model": "MacBookPro9,1"}`), so an OS-layer recipe names no Mac: a target without
it installs nothing, and a target naming another Mac is refused rather than given rows that are not its own.

The rows are OCLP's, copied from `payloads/Kexts/Plists` of OpenCore Legacy Patcher 3.0.0-rc.5 (upstream commit
`e2107e05d9ce574e9ac3fd8b223e20a2edb7ba53`), BSD 4-Clause; see [NOTICE.md](../../NOTICE.md). The NVIDIA graphics
drivers themselves are OCLP's `Nvidia Kepler` patch set, which `tools/oclp-hardware/profiles/mbp91.json` selects for
this target (ten patch sets instead of the 9,2's nine).

## What this does not claim

Nothing here was measured on a MacBookPro9,1, and one thing in front of the ceremony is not established in this tree:
**that a Darwin 27 image still contains the three drivers at all** (`AppleMuxControl.kext` and
`AppleGraphicsDevicePolicy.kext` inside `AppleGraphicsControl.kext/Contents/PlugIns`, AGPM in `IOPlatformPluginFamily`).
Apple dropped both machines' models, and a kext with no model left is a candidate for removal; none of this tree's
lists of the image's extensions is a S/L/E inventory, so this fork cannot yet say either way. If the drivers are gone,
these three overrides load and attach to nothing: the evidence is `kextstat | grep -i -e MuxControl -e DevicePolicy -e
AGPM` on the first boot, and if it comes back empty the missing piece is the drivers themselves — OCLP's own
`Legacy GMUX` patch set ported from the 10.12.6 donor into this set. Both outcomes are written down in
[docs/PROGRESS-mbp91.md](../../docs/PROGRESS-mbp91.md) as the first thing the first boot settles.

Beyond that: whether Darwin 27's WindowServer and SkyLight actually change GPU through the GMUX, what happens on sleep
and wake across a switch, and the Thunderbolt display path are per-boot observations, also listed there.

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

- r3 2026-12-02 The three specs name OCLP as the origin of the bytes they edit: the ESP is the OpenCore layer, and
  what `src/gmux_overrides.py` writes there is OCLP's payload plist (under our bundle identifier), so `origin.kind` is
  `oclp`, not `hao`. The ledger refused the old kind (spec origin hao, but the file comes from oclp); what it installs
  is unchanged.
- r2 2026-12-01 The three plists are declared as what they are: specs applied by OpenCore on the target, not whole
  files from OCLP. An origin with no row and no source is deferred by the materialiser, so the previous declaration
  could not compose — and it named OCLP as the source of bytes OCLP does not carry.
- r1 2026-12-01 New: the MacBookPro9,1 target, its ten OCLP patch sets and its three GMUX overrides, from OCLP's own rows.
