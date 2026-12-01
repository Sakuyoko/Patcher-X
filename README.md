<div align="center">

# Patcher-X

**macOS 27 (Golden Gate) on a 15-inch Mid 2012 MacBook Pro — the MacBookPro9,1 with two GPUs.**

*Developer preview. Test Macs only. Nothing here has been installed on the 15-inch yet.*

</div>

---

## What this is

Patcher-X builds a **USB installer for MacBookPro9,1**: a 2012 15-inch MacBook Pro with a Core i7-3615QM, 16 GB of
RAM, a 512 GB SSD, **Intel HD 4000 and NVIDIA GeForce GT 650M behind Apple's GMUX**, and the stock **BCM4331** Wi-Fi
card. You make the installer on any Mac — Intel or Apple silicon — and install from it.

It started as `hao-patcher`, whose target was the 13-inch MacBookPro9,2. The whole pipeline, the OS layer and every
fix are that project's work; this line adds what the 15-inch needs and leaves the 13-inch image as it was. The
upstream project is credited in [Credits](#credits).

Why a fork at all: the 13-inch and the 15-inch are the same Ivy Bridge platform with **one** difference that reaches
three kernel extensions — the GMUX and the card it switches to.

## What this line adds over the 13-inch image

| Addition | What it does | Where |
|---|---|---|
| **GMUX overrides** | Puts the MacBookPro9,1 rows back into AppleMuxControl, AppleGraphicsDevicePolicy and AppleGraphicsPowerManagement as three codeless kexts plus their `Kernel.Add` entries | [`patches/opencore-mbp91`](patches/opencore-mbp91/README.md) |
| **`Nvidia Kepler` patch set** | Ten OCLP patch sets instead of nine: GeForce, NVDAResman, NVDAGK100Hal, NVDAStartup and the GL/MTL/VA/AIR bundles from Catalina, plus ImageIO, CMPhoto and GPUCompiler from the donor | `tools/oclp-hardware/profiles/mbp91.json` |
| **`revblock=gmux`** | Only a dual-GPU Mac gets it: `media` becomes `gmux,media` | `pipeline/targets/mbp91.json` |
| **Model gates, pack, profile, set, assembly** | A 9,1 image that plans clean, end to end | `pipeline/targets`, `packs`, `pipeline/profiles`, `pipeline/sets`, `pipeline/assemblies` |
| **Wi-Fi recorded as hardware** | The stock card is a BCM4331 (`0x14e4:0x4331`), which OCLP files under `AirPortBrcm4360` — the Modern Wireless path, not Legacy. The injector is what gives `0x4331` a personality in `AirPortBrcmNIC`, whose own match is `0x43ba/0x43a3/0x43a0` only | `platform_data.wireless` |
| **A second Mac: iMac13,2** | The 27-inch Late 2012 iMac: the same ten patch sets and its own pack. **No GMUX work** — it has one display GPU (a GeForce GTX 660M/675MX/680MX) and no mux, unlike the 15-inch; the HD 4000 is an iGPU with no display output. Its Wi-Fi sits on RP03 instead of RP02 | [`docs/PROGRESS-imac132.md`](docs/PROGRESS-imac132.md) |

### The GMUX, in one paragraph

macOS drives the panel switch from three codeless kexts, each of which decides what to do per machine model from a
table. This model's rows went away with official support, so each driver falls back to its `Default` behaviour — and
AppleMuxControl's `Default` is `NVDATesla,NVDA`, a pre-Kepler configuration, against this Mac's `Config4` (one Intel
frame buffer against four NVIDIA ones, `Policy 48`, `EnergySavingPolicy 1`). `opencore-mbp91` hands the drivers their
tables back without touching Apple's files: the rows are OCLP's, byte for byte, and the kexts are ours.

The overrides attach to classes **inside Apple's own kexts**. If a Darwin 27 image no longer ships those kexts, a
codeless override would load and attach to nothing — so the installer looks. Given the image's mounted System volume
(`$SYS`) it checks each driver bundle and **leaves out, and names, every override whose driver is not there**; without
it, it installs all three and claims nothing either way.

## Status

**Built and planned on this tree. Not yet installed on a MacBookPro9,1 or an iMac13,2.** This is the honest
boundary: everything below is true of the repository, and nothing below is a claim about a machine that has not run
it.

What the first boot settles is kept in **[docs/PROGRESS-mbp91.md](docs/PROGRESS-mbp91.md)**, in the order it settles
it — whether the three drivers are in the image at all, whether the overrides bind, which GPU drives the panel, sleep
and wake across the mux, and the radio on this chassis. `kextstat`, `ioreg` and `system_profiler` commands for each are
in that file.

The 27-inch iMac (iMac13,2) is the third target: the same recipes plus its own pack. It is **not** a second GMUX
machine — the panel hangs off a single NVIDIA Kepler card, with no mux and the HD 4000 unwired — so it needs no mux
override and none was invented for it. What it needs instead is the `Nvidia Kepler` patch set, which is mandatory
there rather than an extra. What is unmeasured on it is **[docs/PROGRESS-imac132.md](docs/PROGRESS-imac132.md)**;
nothing about it has been read off the machine.

The 13-inch status, from upstream, is inherited unmeasured on these models: `docs/progress.md`, and the table in
[docs/gallery.md](docs/gallery.md) for what the graphics stack does once it runs.

## Risks

**Reduced security.** This is a developer preview with reduced security, not as secure as macOS on a supported Mac.
System Integrity Protection is partly off, Apple Mobile File Integrity (code-signature enforcement) is relaxed, and
the sealed system volume and Secure Boot are off. Install it only on a Mac that holds nothing you need to protect.

Use it only on a **dedicated test Mac** whose contents you can lose.

- Installing an image **overwrites the whole target disk**.
- [docs/security.md](docs/security.md) lists every security change. Report a vulnerability privately — see
  [SECURITY.md](SECURITY.md).
- hao-runtime changes System files in place and has no uninstaller; its binary translation is experimental and can
  crash programs or damage their data.
- To recover: hold **Option** at startup and boot another disk or Internet Recovery (**Command-Option-R**), reset NVRAM
  (**Command-Option-P-R**), then erase the disk and reinstall a supported macOS or restore a backup.

## Install

On a Mac running macOS 13 or newer — **not** one already running this system — with a USB drive of at least 64 GB and
about 26 GB free. This fork publishes no installer of its own, and there is none to publish yet: the image has not been
built for a MacBookPro9,1. The command below is upstream's kit, which makes the 13-inch image; the 15-inch image is what
`pipeline/` in this repository assembles once built.

```sh
curl -fsSL https://github.com/lythka/hao-assets/releases/download/27.2.1-26B131.1/hao -o hao && sh hao
```

Choose the target Mac and the USB drive, confirm, and enter your password when asked. Making the installer takes about
25 minutes after the downloads (more than 20 GB). The preview is unsigned: `hao` says so and checks every file against
the release's checksums.

Then boot the MacBook Pro from **EFI Boot** and run `/Volumes/HAO/install` in Recovery's Terminal. For a problem, run
`hao report` on the installed Mac, or `sh hao report` on the build Mac. Full requirements and steps:
[docs/install.md](docs/install.md).

## Building

For developers, from a clean clone:

```sh
git clone https://github.com/Sakuyoko/Patcher-X && cd Patcher-X
python3 -I pipeline/patches.py check                        # every recipe follows the format
python3 -I pipeline/patches.py matrix --check               # every set plans on every build it names
python3 -B -W ignore -m unittest discover -s pipeline/tests # the pipeline's tests
python3 -B -m unittest discover -s patches/opencore-mbp91/tests
```

The 9,1 image is `pipeline/profiles/mbp91-beta-v0.0.1.json`; `pipeline/patches.py set` prints its recipe order.
[docs/building.md](docs/building.md) covers the inputs, what the build does and testing in QEMU;
[docs/architecture.md](docs/architecture.md) explains how the pieces fit; [CONTRIBUTING.md](CONTRIBUTING.md) the tests
and conventions, including a worked example from a clean clone to a pull request.

| Path | Contents |
|---|---|
| `pipeline/` | Image assembly, input rows, targets, profiles and sets |
| `patches/` | Installation recipes, one folder per fix ([catalog](docs/PATCHES.md)) |
| `tools/` | Fix builders, input preparation, image and QEMU tools |
| `cache/` | Metal library and shader generators |
| `docs/` | Status, architecture, inputs and build guide |

## Documentation

| Document | Read it for |
|---|---|
| [docs/PROGRESS-mbp91.md](docs/PROGRESS-mbp91.md) | **The 15-inch**: what is done, what the research established, what only a first boot can settle |
| [docs/PROGRESS-imac132.md](docs/PROGRESS-imac132.md) | **The 27-inch iMac**: what is done, what the research established, what only a first boot can settle |
| [docs/progress.md](docs/progress.md) | Upstream's detailed status and every fix |
| [docs/install.md](docs/install.md) | Requirements, the USB installer, the Recovery step |
| [docs/building.md](docs/building.md) | Building an image, and QEMU |
| [docs/architecture.md](docs/architecture.md) | How the layers fit |
| [docs/security.md](docs/security.md) | Every security change |
| [docs/PATCHES.md](docs/PATCHES.md) | The recipe catalog |
| [docs/gallery.md](docs/gallery.md) | Screenshots |

## Credits

Built on [OpenCore Legacy Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher),
[OpenCore](https://github.com/acidanthera/OpenCorePkg), [Lilu](https://github.com/acidanthera/Lilu),
[MacKernelSDK](https://github.com/acidanthera/MacKernelSDK),
[MetallibSupportPkg](https://github.com/dortania/MetallibSupportPkg),
[Apple's XNU sources](https://github.com/apple-oss-distributions/xnu) and [QEMU](https://www.qemu.org/), and on the
upstream `hao-patcher` project this line forks. Each tool's `NOTICE.md` lists the third-party source it carries.

This product includes software developed by Dortania and the OpenCore Legacy Patcher contributors.

## License

Original code is available under the [MIT license](LICENSE). Third-party code and Apple components keep their own
terms; see [NOTICE.md](NOTICE.md).
