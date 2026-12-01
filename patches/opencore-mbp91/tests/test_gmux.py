"""The GMUX overrides: each personality is OCLP's, whole; install is idempotent; the model decides whether anything is
installed.

python3.14 -I -B -m unittest discover -s patches/opencore-mbp91/tests
"""
import io
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

PATCH = Path(__file__).resolve().parents[1]
TOP = PATCH.parents[1]
SRC = PATCH / 'src'
TARGET = json.loads((TOP / 'pipeline/targets/mbp91.json').read_text())
DATA = SRC / 'gmux'
# OCLP 3.0.0-rc.5's payload plists, when the caller has a checkout: every personality key is compared with them.
OCLP_PAYLOADS = os.environ.get('HAO_OCLP_PAYLOADS')


def have_oclp():
    """Whether the caller's OCLP checkout really holds the three payload plists. An unset variable and a stale path
    both mean the same thing: the comparison cannot be made here, and the test is skipped rather than passed off."""
    if not OCLP_PAYLOADS:
        return False
    return all((Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist').is_file() for plist, _ in PLISTS.values())

sys.path.insert(0, str(SRC))
import gmux_overrides  # noqa: E402

PLISTS = {'AMC-Override': ('AppleMuxControl', 'AppleMuxControl'),
          'AGDP-Override': ('AppleGraphicsDevicePolicy', 'AppleGraphicsDevicePolicy'),
          'AGPM-Override': ('AppleGraphicsPowerManagement', 'AGPM')}


def oclp_personality(plist, personality):
    return plistlib.loads((Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist').read_bytes())['IOKitPersonalities'][personality]


class Data(unittest.TestCase):
    def test_every_override_is_for_this_model(self):
        for name, (plist, personality) in PLISTS.items():
            rows = json.loads((DATA / (plist + '.json')).read_text())
            self.assertEqual(rows['key'], TARGET['model'], plist)
            self.assertEqual(rows['personality'], personality, plist)
            self.assertIn(rows['key'], rows['personality_keys'][rows['table']], plist)

    def test_the_matched_keys_are_apples(self):
        # what decides whether our personality binds at all, from Apple's own plist (via OCLP's copy)
        mux = json.loads((DATA / 'AppleMuxControl.json').read_text())['personality_keys']
        self.assertEqual((mux['IOClass'], mux['IONameMatch'], mux['IOProviderClass'], mux['IOProbeScore']),
                         ('AppleMuxControl', 'GMUX', 'IOACPIPlatformDevice', 1000))
        policy = json.loads((DATA / 'AppleGraphicsDevicePolicy.json').read_text())['personality_keys']
        self.assertEqual((policy['IOClass'], policy['IOProviderClass'], policy['IOResourceMatch']),
                         ('AppleGraphicsDevicePolicy', 'AppleGraphicsDeviceControl', 'IOKit'))
        power = json.loads((DATA / 'AppleGraphicsPowerManagement.json').read_text())['personality_keys']
        self.assertEqual((power['IOClass'], power['IONameMatch'], power['IOProviderClass']),
                         ('AGPMController', 'AGPMEnabler', 'IOPlatformPluginDevice'))

    def test_the_target_names_the_model(self):
        self.assertEqual(TARGET['platform_data']['gmux']['model'], 'MacBookPro9,1')
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            self.assertEqual(override.rows['key'], TARGET['model'])

    def test_no_target_data_no_overrides(self):
        self.assertEqual(gmux_overrides.overrides({}), [])
        self.assertEqual(gmux_overrides.overrides(None), [])
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'note': 'no model'}})          # a model is never guessed
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'model': 'MacBookPro9,2'}})    # rows of another Mac

    @unittest.skipUnless(have_oclp(), 'set HAO_OCLP_PAYLOADS to an OCLP checkout with payloads/')
    def test_the_whole_bundle_is_oclps_apart_from_our_identity(self):
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            plist, _ = PLISTS[override.name]
            theirs = plistlib.loads((Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist').read_bytes())
            ours = override.info_plist()
            skip = {'CFBundleIdentifier', 'CFBundleName'}            # ours by design
            diff = sorted(k for k in set(ours) | set(theirs) if k not in skip and ours.get(k) != theirs.get(k))
            self.assertEqual(diff, [], override.name)

    @unittest.skipUnless(have_oclp(), 'set HAO_OCLP_PAYLOADS to an OCLP checkout with payloads/')
    def test_each_personality_is_oclps_whole(self):
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            plist, personality = PLISTS[override.name]
            self.assertEqual(override.personality(), oclp_personality(plist, personality), override.name)

    @unittest.skipUnless(have_oclp(), 'set HAO_OCLP_PAYLOADS to an OCLP checkout with payloads/')
    def test_this_models_row_is_the_one_oclp_ships(self):
        rows = {n: oclp_personality(*PLISTS[n]) for n in PLISTS}
        self.assertEqual(rows['AMC-Override']['ConfigMap']['MacBookPro9,1'], 'Config4')   # one Intel FB, four NVIDIA
        self.assertEqual(rows['AMC-Override']['Config4']['NumberFramebuffers1'], 4)
        self.assertEqual(rows['AMC-Override']['Config4']['Policy'], 48)
        self.assertEqual(rows['AMC-Override']['Default']['FBDriver0'], 'NVDATesla,NVDA')  # the pre-Kepler default
        self.assertEqual(rows['AGDP-Override']['ConfigMap']['MacBookPro9,1'], 'none')
        machines = rows['AGPM-Override']['Machines']['MacBookPro9,1']
        self.assertEqual(sorted(machines), ['GFX0', 'IGPU'])
        self.assertEqual(machines['GFX0']['control-id'], 17)

    def test_oclp_installs_all_three_for_this_model(self):
        # OCLP's own rule (efi_builder/graphics_audio.py): AGDP only for its AGDPSupport models, AMC for MacBookPro9,1
        # under a spoof, AGPM for every model not in NoAGPMSupport. This Mac is in AGDPSupport and not in
        # NoAGPMSupport, and the image builds with serial_settings None (no spoof), so the image itself carries none of
        # the three: the recipe is what puts them there.
        self.assertEqual(TARGET['efi_build']['settings']['serial_settings'], 'None')
        self.assertEqual(len(gmux_overrides.overrides(TARGET['platform_data'])), 3)


class Plists(unittest.TestCase):
    def setUp(self):
        self.overrides = {o.name: o for o in gmux_overrides.overrides(TARGET['platform_data'])}

    def test_our_bundle_apples_personality(self):
        for name, override in self.overrides.items():
            plist = override.info_plist()
            self.assertEqual(plist['CFBundleIdentifier'], 'com.hao.gmux.' + name)
            self.assertEqual(list(plist['IOKitPersonalities']), [override.rows['personality']])
            # OCLP's own bundle-level values: the kexts a Mac boots through are in the safe-boot set too
            for key, value in override.rows['bundle'].items():
                self.assertEqual(plist.get(key), value, key)
            personality = plist['IOKitPersonalities'][override.rows['personality']]
            self.assertEqual(personality['CFBundleIdentifier'], override.rows['personality_keys']['CFBundleIdentifier'])

    def test_the_mux_keeps_apples_category_and_this_models_configuration(self):
        mux = self.overrides['AMC-Override'].personality()
        self.assertEqual(mux['IOMatchCategory'], 'AppleMuxControl')      # how the class match is made; not ours to change
        self.assertEqual(mux['ConfigMap']['MacBookPro9,1'], 'Config4')
        self.assertEqual(mux['Config4']['FBDriver0'], 'AppleIntelFramebuffer')     # Config4's fields, not Default's
        self.assertEqual(mux['Config4']['FBDriver1'], 'NVDA')
        self.assertEqual((mux['Config4']['NumberFramebuffers0'], mux['Config4']['NumberFramebuffers1']), (1, 4))
        self.assertEqual(mux['Config4']['Policy'], 48)

    def test_the_policy_keeps_apples_none_and_the_unused_tables(self):
        policy = self.overrides['AGDP-Override'].personality()
        self.assertEqual(policy['ConfigMap']['MacBookPro9,1'], 'none')
        self.assertEqual(policy['Default'], {'none': ''})                 # what "none" names
        self.assertIn('Config1', policy)                                  # other models' tables: OCLP's, kept whole

    def test_the_power_table_has_both_gpus_and_no_category(self):
        power = self.overrides['AGPM-Override'].personality()
        self.assertNotIn('IOMatchCategory', power)                        # Apple's has none: provider-name match
        machines = power['Machines']['MacBookPro9,1']
        self.assertEqual(sorted(machines), ['GFX0', 'IGPU'])
        self.assertEqual(machines['GFX0']['control-id'], 17)
        self.assertEqual(machines['IGPU']['control-id'], 16)

    def test_a_codeless_kext_has_no_executable(self):
        for name in self.overrides:
            entry = gmux_overrides.kernel_entry(self.overrides[name])
            self.assertEqual(entry['ExecutablePath'], '')
            self.assertEqual(entry['BundlePath'], name + '.kext')
            self.assertTrue(entry['Enabled'])


class Install(unittest.TestCase):
    def esp(self, nvidia=True):
        root = Path(tempfile.mkdtemp())
        (root / 'EFI/OC/Kexts').mkdir(parents=True)
        (root / 'EFI/OC/config.plist').write_bytes(plistlib.dumps({'Kernel': {'Add': []}}))
        if nvidia:
            folder = root / 'EFI/OC/Kexts/NVDAResman.kext/Contents'
            folder.mkdir(parents=True)
            (folder / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'com.apple.nvidia.driver.NVDAResman'}))
        return root

    def kernel(self, esp):
        return [k['BundlePath'] for k in plistlib.loads((esp / 'EFI/OC/config.plist').read_bytes())['Kernel']['Add']]

    def test_installs_three_and_adds_three_entries_once(self):
        esp = self.esp()
        self.assertEqual(gmux_overrides.install(esp, TARGET['platform_data'], out=io.StringIO()),
                         ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        gmux_overrides.install(esp, TARGET['platform_data'], out=io.StringIO())
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        for name in self.kernel(esp):
            info = plistlib.loads((esp / 'EFI/OC/Kexts' / name / 'Contents/Info.plist').read_bytes())
            self.assertEqual((info['CFBundlePackageType'], info['CFBundleIdentifier']),
                             ('KEXT', 'com.hao.gmux.' + name[:-5]))

    def test_the_same_three_with_or_without_the_nvidia_driver(self):
        # the drivers are Apple's or OCLP's System kexts, not ESP kexts: a missing NVDAResman.kext in Kernel.Add does
        # not make the display policy pointless (OCLP adds it for this model either way)
        for nvidia in (True, False):
            esp = self.esp(nvidia=nvidia)
            gmux_overrides.install(esp, TARGET['platform_data'], out=io.StringIO())
            self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])

    def test_a_driver_this_image_does_not_carry_is_left_out_and_named(self):
        # Apple's kexts decide this, not this repository: given the image's System volume the install looks, and an
        # override whose driver bundle is absent is not written and not added.
        system = Path(tempfile.mkdtemp())
        for driver in ('AppleGraphicsControl.kext/Contents/PlugIns/AppleMuxControl.kext',
                       'AppleGraphicsControl.kext/Contents/PlugIns/AppleGraphicsDevicePolicy.kext'):
            (system / 'System/Library/Extensions' / driver).mkdir(parents=True)
        esp = self.esp()
        out = io.StringIO()
        written = gmux_overrides.install(esp, TARGET['platform_data'], out=out, system=system)
        self.assertEqual(written, ['AMC-Override.kext', 'AGDP-Override.kext'])
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext'])
        self.assertIn('AGPM-Override', out.getvalue())
        self.assertIn('no such class in this image', out.getvalue())

    def test_an_image_with_none_of_the_three_installs_nothing_and_says_which(self):
        system = Path(tempfile.mkdtemp())          # a System volume of a build that dropped all three
        esp = self.esp()
        out = io.StringIO()
        self.assertEqual(gmux_overrides.install(esp, TARGET['platform_data'], out=out, system=system), [])
        self.assertEqual(self.kernel(esp), [])
        for driver in ('AppleMuxControl', 'AppleGraphicsDevicePolicy', 'AppleGraphicsPowerManagement'):
            self.assertIn(driver, out.getvalue())

    def test_without_a_system_volume_nothing_is_claimed_about_the_drivers(self):
        # the check needs the image; without it the plan is the three, as it always was, and no verdict is printed
        self.assertIsNone(gmux_overrides.drivers(None))
        self.assertEqual([why for _, why in gmux_overrides.plan(Path('.'), TARGET['platform_data'])], [None, None, None])

    def test_each_override_names_the_apple_kext_that_carries_its_class(self):
        # the paths are Apple's layout and OCLP's own payloads confirm where the three live
        paths = {spec['name']: gmux_overrides.override_driver(spec) for spec in gmux_overrides.OVERRIDES}
        self.assertEqual(paths, {
            'AMC-Override': 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/AppleMuxControl.kext',
            'AGDP-Override': 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/AppleGraphicsDevicePolicy.kext',
            'AGPM-Override': 'System/Library/Extensions/IOPlatformPluginFamily.kext/Contents/PlugIns/AppleGraphicsPowerManagement.kext'})

    def test_an_esp_with_kexts_from_another_model_installs_nothing(self):
        esp = self.esp()
        self.assertEqual(gmux_overrides.install(esp, {}, out=io.StringIO()), [])
        self.assertEqual(self.kernel(esp), [])

    def test_the_cli_reads_the_target_and_changes_nothing_in_plan(self):
        esp = self.esp()
        before = (esp / 'EFI/OC/config.plist').read_bytes()
        out = subprocess.run([sys.executable, '-I', str(SRC / 'gmux_overrides.py'), 'plan', '--esp', str(esp),
                              '--target', str(TOP / 'pipeline/targets/mbp91.json')],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(len([l for l in out.stdout.splitlines() if l.endswith('install')]), 3)
        self.assertEqual(before, (esp / 'EFI/OC/config.plist').read_bytes())
        out = subprocess.run([sys.executable, '-I', str(SRC / 'gmux_overrides.py'), 'install', '--esp', str(esp),
                              '--target', str(TOP / 'pipeline/targets/mbp91.json')],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('Kernel.Add', out.stdout)


if __name__ == '__main__':
    unittest.main()
