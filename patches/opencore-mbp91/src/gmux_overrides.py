"""Install this Mac's GMUX overrides into the image's OpenCore ESP, as codeless kexts of our own.

  gmux_overrides.py plan --esp ESP [--target TARGET.json | --target-data FILE]
        one line per override: name, the class it attaches to, and "install" or why it is left out
  gmux_overrides.py install --esp ESP [--target TARGET.json | --target-data FILE]
        write the overrides into ESP/EFI/OC/Kexts and add them to ESP/EFI/OC/config.plist's Kernel.Add

A 2011-2012 dual-GPU MacBook Pro switches its panel between the Intel iGPU and the NVIDIA dGPU through Apple's GMUX.
macOS drives the switch from three codeless kexts: AppleMuxControl (the mux), AppleGraphicsDevicePolicy (which frame
buffer a display is activated on) and AppleGraphicsPowerManagement (the GPUs' power states). Each decides what to do
for a machine from a table keyed by the machine's model, and this model's rows went away with macOS's support for it.
The released drivers still contain the code paths, so an override kext that carries this model's rows and matches the
same providers hands the drivers their tables back without touching Apple's files. OCLP does the same on the Macs
whose models it keeps out of its AGDPSupport/NoAGPMSupport lists; this model is in neither, so its rows are not
installed by OCLP's own OpenCore build and this recipe adds them.

The rows are OCLP's (payloads/Kexts/Plists in OpenCore Legacy Patcher 3.0.0-rc.5, BSD 4-Clause, NOTICE.md), copied
unchanged into src/gmux/*.json with the keys the drivers match on. This installer rebuilds each plist from that data,
leaves out an override whose driver this image does not carry (given the mounted System volume; see below), and adds
no Kernel.Add entry that is already there, so it can run twice. The target's platform_data
names the model the rows are keyed by ("gmux" -> "model"); a target without it installs nothing, and not a row is
guessed.

Each personality keeps Apple's IOMatchCategory where Apple's plist has one: the mux and the display policy are
matched by class, and a different category there would stop them matching at all. AGPM matches by provider name
(AGPMEnabler) and has no category in Apple's plist, so ours has none either. A row the table names by reference
(AppleGraphicsDevicePolicy's "none") is written as the entry it names, exactly as OCLP's plist has it.

The overrides attach to classes inside Apple's own kexts; if a Darwin 27 image no longer ships them, a codeless
override would load and attach to nothing. Nothing in this repository lists a build's System kexts, so the install
looks: given --system (the image's mounted System volume) it leaves out, and names, every override whose driver bundle
is not there. docs/PROGRESS-mbp91.md keeps the rest open either way.

What this does NOT establish: that Darwin 27's WindowServer changes GPU through the GMUX at all, that a switch
survives sleep and wake, or what Thunderbolt displays do. Those are per-boot observations of a real MacBookPro9,1.
"""
import argparse
import json
import os
import plistlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / 'gmux'
BUNDLE_PREFIX = 'com.hao.gmux'

# One override: the JSON file holding its rows. All three are installed for a Mac whose model has GMUX rows (OCLP's
# build does the same: its AGDPSupport list is the Macs it adds the display-policy override for, and MacBookPro9,1 is
# in it).
OVERRIDES = (
    dict(name='AMC-Override', data='AppleMuxControl.json'),
    dict(name='AGDP-Override', data='AppleGraphicsDevicePolicy.json'),
    dict(name='AGPM-Override', data='AppleGraphicsPowerManagement.json'),
)


class Override:
    """One override: our kext identifier, and the personality from src/gmux/<data> (OCLP's, whole)."""

    def __init__(self, spec, rows):
        self.name = spec['name']
        self.rows = rows
        self.bundle_id = BUNDLE_PREFIX + '.' + self.name

    def personality(self):
        """OCLP's personality as it is, whole: every personality key it has — the tables of the other models too —
        and nothing of ours but nothing removed either. The row this Mac reads is in there by its own model name."""
        return dict(self.rows['personality_keys'])

    def info_plist(self):
        """The bundle OCLP's plist describes, under our identifier. Everything OCLP ships is carried over: the
        version it uses, #OSBundleLibraries (the dependency on Apple's own kext, which is what makes this a replacement
        for the personality inside it rather than a second kext of the same class), the safe-boot membership, and the
        copyright that says whose data this is."""
        out = {
            'CFBundleDevelopmentRegion': 'English',
            'CFBundleIdentifier': self.bundle_id,
            'CFBundleInfoDictionaryVersion': '6.0',
            'CFBundleName': self.name,
            'CFBundlePackageType': 'KEXT',
            'CFBundleShortVersionString': '9.9.9',
            'CFBundleSignature': '????',
            'CFBundleVersion': '9.9.9',
            'IOKitPersonalities': {self.rows['personality']: self.personality()},
        }
        out.update(self.rows['bundle'])
        return out

    def bundle_path(self):
        return self.name + '.kext'


def overrides(data):
    """The overrides to install for DATA (the target's platform_data): [] when it names no "gmux" model."""
    spec = (data or {}).get('gmux')
    if not spec:
        return []
    model = spec.get('model')
    if not model:
        raise ValueError('platform_data gmux: no "model" (the Mac the rows are keyed by)')
    out = []
    for entry in OVERRIDES:
        rows = json.loads((DATA / entry['data']).read_text())
        if rows['key'] != model:
            raise ValueError('%s: its rows are for %s, the target names %s' % (entry['data'], rows['key'], model))
        out.append(Override(entry, rows))
    return out


def provided(esp):
    """The bundle identifiers the ESP's own kexts provide (its EFI/OC/Kexts); empty when there are none. The tests use
    it to show the overrides cover Apple's own kexts; nothing in the install depends on it."""
    ids = set()
    for plist in sorted((Path(esp) / 'EFI/OC/Kexts').glob('*.kext/Contents/Info.plist')):
        try:
            ids.add(plistlib.loads(plist.read_bytes()).get('CFBundleIdentifier', ''))
        except Exception:                                  # a kext that will not parse is not a kext to read
            continue
    return ids


def drivers(system):
    """{override name: the driver bundle that carries its personality}, and which of them SYSTEM has.

    The overrides attach to classes inside Apple's own kexts (AMC and AGDP in AppleGraphicsControl.kext/Contents/PlugIns,
    AGPM in IOPlatformPluginFamily.kext). Whether a Darwin 27 image still ships them can only be read off the image, not
    off this repository, so the install looks and says. Returns {driver bundle: True/False}, or None without SYSTEM.

    SYSTEM is the mounted System volume of the image being assembled ($SYS). Without it nothing is claimed either way:
    the check reports None and every override is installed as before."""
    if not system:
        return None
    system = Path(system)
    found = {}
    for override in OVERRIDES:
        driver = override_driver(override)
        found[driver] = (system / driver).exists()
    return found


def override_driver(spec):
    """The Apple kext bundle that carries SPEC's personality, relative to the System volume. SPEC is an override or
    one of OVERRIDES."""
    name = spec.name if isinstance(spec, Override) else spec['name']
    return {
        'AMC-Override': 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/AppleMuxControl.kext',
        'AGDP-Override': 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/AppleGraphicsDevicePolicy.kext',
        'AGPM-Override': 'System/Library/Extensions/IOPlatformPluginFamily.kext/Contents/PlugIns/AppleGraphicsPowerManagement.kext',
    }[name]


def plan(esp, data, system=None):
    """[(override, why it is left out or None)] for DATA on ESP.

    With SYSTEM (the image's mounted System volume) an override whose driver is not in the image is left out and says
    so: a codeless kext that matches no class would load and attach to nothing, and installing it would make the patch
    log claim a table nobody reads. Without SYSTEM every override is planned, as before."""
    found = drivers(system)
    out = []
    for override in overrides(data):
        if found is not None and not found[override_driver(override)]:
            out.append((override, 'no such class in this image: ' + override_driver(override)))
        else:
            out.append((override, None))
    return out


def kernel_entry(override):
    return {'Arch': 'Any', 'BundlePath': override.bundle_path(),
            'Comment': 'hao: this Mac\'s GMUX rows (%s)' % override.rows['personality'],
            'Enabled': True, 'ExecutablePath': '', 'MaxKernel': '', 'MinKernel': '',
            'PlistPath': 'Contents/Info.plist'}


def install(esp, data, out=sys.stdout, system=None):
    """Write every planned override under ESP and add it to the config; return the bundle paths written. SYSTEM (the
    image's System volume) lets plan() leave out the overrides whose driver this image does not carry."""
    esp = Path(esp)
    config_path = esp / 'EFI/OC/config.plist'
    config = plistlib.loads(config_path.read_bytes())
    add = config.setdefault('Kernel', {}).setdefault('Add', [])
    written = []
    for override, skip in plan(esp, data, system):
        if skip:
            print('%-14s left out: %s' % (override.name, skip), file=out)
            continue
        folder = esp / 'EFI/OC/Kexts' / override.bundle_path() / 'Contents'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'Info.plist').write_bytes(plistlib.dumps(override.info_plist(), sort_keys=True))
        written.append(override.bundle_path())
        if not any(k.get('BundlePath') == override.bundle_path() for k in add):
            add.append(kernel_entry(override))
            print('%-14s installs %s; Kernel.Add' % (override.name, override.rows['personality']), file=out)
        else:
            print('%-14s installs %s; Kernel.Add already had it' % (override.name, override.rows['personality']),
                  file=out)
    if not written:
        print('gmux: nothing installed (the target names no GMUX model, or no override applies)', file=out)
        return []
    config_path.write_bytes(plistlib.dumps(config))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('plan', 'install'))
    parser.add_argument('--esp', type=Path, required=True)
    parser.add_argument('--target', type=Path, help="a target JSON file: its platform_data is read")
    parser.add_argument('--target-data', type=Path, help='the platform_data alone (default: HAO_TARGET_DATA)')
    parser.add_argument('--system', type=Path, help="the image's mounted System volume ($SYS): the overrides whose "
                        "driver this image does not carry are left out, and said to be")
    args = parser.parse_args(argv)
    if args.target:
        data = json.loads(args.target.read_text()).get('platform_data', {})
    else:
        path = args.target_data or (Path(os.environ['HAO_TARGET_DATA']) if os.environ.get('HAO_TARGET_DATA') else None)
        data = json.loads(path.read_text()) if path and path.is_file() else {}
    if args.command == 'plan':
        for override, skip in plan(args.esp, data, args.system):
            print('%-14s %-28s %s' % (override.name, override.rows['personality'], skip or 'install'))
        return 0
    install(args.esp, data, system=args.system)
    return 0


if __name__ == '__main__':
    sys.exit(main())
