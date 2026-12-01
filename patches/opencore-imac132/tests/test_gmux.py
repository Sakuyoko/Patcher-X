"""The iMac13,2's GMUX overrides: each personality is OCLP's, whole; install is idempotent; the model decides whether
anything is installed, and no mux override is invented for a model OCLP has no row for.

python3.14 -I -B -m unittest discover -s patches/opencore-imac132/tests
"""
import io
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PATCH = Path(__file__).resolve().parents[1]
TOP = PATCH.parents[1]
SRC = PATCH / 'src'
TARGET = json.loads((TOP / 'pipeline/targets/imac132.json').read_text())
DATA = SRC / 'gmux'
# OCLP 3.0.0-rc.5's payload plists, when the caller has a checkout: every personality key is compared with them.
OCLP_PAYLOADS = os.environ.get('HAO_OCLP_PAYLOADS')

PLISTS = {'AGDP-Override': ('AppleGraphicsDevicePolicy', 'AppleGraphicsDevicePolicy'),
          'AGPM-Override': ('AppleGraphicsPowerManagement', 'AGPM')}


def have_oclp():
    """Whether the caller's OCLP checkout really holds the payload plists. An unset variable and a stale path both
    mean the same thing: the comparison cannot be made here, and the test is skipped rather than passed off."""
    if not OCLP_PAYLOADS:
        return False
    return all((Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist').is_file() for plist, _ in PLISTS.values())


sys.path.insert(0, str(SRC))
import gmux_overrides  # noqa: E402


def oclp_personality(plist, personality):
    path = Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist'
    return plistlib.loads(path.read_bytes())['IOKitPersonalities'][personality]


class Data(unittest.TestCase):
    def test_every_override_is_for_this_model(self):
        self.assertEqual(sorted(PLISTS), sorted(o['name'] for o in gmux_overrides.OVERRIDES))
        for name, (plist, personality) in PLISTS.items():
            rows = json.loads((DATA / (plist + '.json')).read_text())
            self.assertEqual(rows['key'], TARGET['model'], plist)
            self.assertEqual(rows['personality'], personality, plist)
            self.assertIn(rows['key'], rows['personality_keys'][rows['table']], plist)

    def test_the_matched_keys_are_apples(self):
        # what decides whether our personality binds at all, from Apple's own plist (via OCLP's copy)
        policy = json.loads((DATA / 'AppleGraphicsDevicePolicy.json').read_text())['personality_keys']
        self.assertEqual((policy['IOClass'], policy['IOProviderClass'], policy['IOResourceMatch']),
                         ('AppleGraphicsDevicePolicy', 'AppleGraphicsDeviceControl', 'IOKit'))
        power = json.loads((DATA / 'AppleGraphicsPowerManagement.json').read_text())['personality_keys']
        self.assertEqual((power['IOClass'], power['IONameMatch'], power['IOProviderClass']),
                         ('AGPMController', 'AGPMEnabler', 'IOPlatformPluginDevice'))

    def test_there_is_no_mux_override_for_this_model(self):
        # OCLP's AMC ConfigMap has no iMac13,2 row (its keys are 04XX-0BXX and MacBookPro9,1), so an override here
        # would carry a table Apple's driver never looks this model up in. src/gmux holds the two tables that do
        # have a row, and nothing else.
        self.assertEqual(sorted(p.name for p in DATA.glob('*.json')),
                         ['AppleGraphicsDevicePolicy.json', 'AppleGraphicsPowerManagement.json'])
        self.assertNotIn('AMC-Override', {o['name'] for o in gmux_overrides.OVERRIDES})

    def test_the_target_names_the_model(self):
        self.assertEqual(TARGET['platform_data']['gmux']['model'], 'iMac13,2')
        self.assertEqual(TARGET['model'], 'iMac13,2')
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            self.assertEqual(override.rows['key'], TARGET['model'])

    def test_no_target_data_no_overrides(self):
        self.assertEqual(gmux_overrides.overrides({}), [])
        self.assertEqual(gmux_overrides.overrides(None), [])
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'note': 'no model'}})          # a model is never guessed
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'model': 'MacBookPro9,1'}})    # rows of another Mac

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
        self.assertEqual(rows['AGDP-Override']['ConfigMap']['iMac13,2'], 'none')
        machines = rows['AGPM-Override']['Machines']['iMac13,2']
        self.assertEqual(sorted(machines), ['GFX0', 'IGPU', 'Vendor10deDevice0fe0', 'Vendor10deDevice11a2',
                                            'Vendor10deDevice11a3'])
        self.assertEqual((machines['GFX0']['control-id'], machines['IGPU']['control-id']), (17, 16))

    @unittest.skipUnless(have_oclp(), 'set HAO_OCLP_PAYLOADS to an OCLP checkout with payloads/')
    def test_oclp_ships_no_mux_row_for_this_model(self):
        # the claim the recipe rests on, read off the payload rather than asserted: AMC's table has no iMac13,2
        amc = oclp_personality('AppleMuxControl', 'AppleMuxControl')
        self.assertNotIn('iMac13,2', amc['ConfigMap'])
        self.assertIn('MacBookPro9,1', amc['ConfigMap'])

    def test_oclp_installs_both_for_this_model_and_the_image_carries_neither(self):
        # OCLP's own rule (efi_builder/graphics_audio.py): AGDP for its AGDPSupport models, AGPM for every model not
        # in NoAGPMSupport, AMC for MacBookPro9,1 alone. This Mac is in AGDPSupport and not in NoAGPMSupport, and the
        # image builds with serial_settings None (no spoof), so the image itself carries neither: the recipe is what
        # puts them there.
        self.assertEqual(TARGET['efi_build']['settings']['serial_settings'], 'None')
        self.assertEqual(len(gmux_overrides.overrides(TARGET['platform_data'])), 2)


class Plists(unittest.TestCase):
    def setUp(self):
        self.overrides = {o.name: o for o in gmux_overrides.overrides(TARGET['platform_data'])}

    def test_our_bundle_apples_personality(self):
        for name, override in self.overrides.items():
            plist = override.info_plist()
            self.assertEqual(plist['CFBundleIdentifier'], 'com.hao.gmux.' + name)
            self.assertEqual(list(plist['IOKitPersonalities']), [override.rows['personality']])
            for key, value in override.rows['bundle'].items():
                self.assertEqual(plist.get(key), value, key)
            personality = plist['IOKitPersonalities'][override.rows['personality']]
            self.assertEqual(personality['CFBundleIdentifier'], override.rows['personality_keys']['CFBundleIdentifier'])

    def test_the_policy_keeps_apples_none_and_the_unused_tables(self):
        policy = self.overrides['AGDP-Override'].personality()
        self.assertEqual(policy['ConfigMap']['iMac13,2'], 'none')
        self.assertEqual(policy['Default'], {'none': ''})                 # what "none" names
        self.assertIn('Config1', policy)                                  # other models' tables: OCLP's, kept whole

    def test_the_power_table_has_both_gpus_and_no_category(self):
        power = self.overrides['AGPM-Override'].personality()
        self.assertNotIn('IOMatchCategory', power)                        # Apple's has none: provider-name match
        machines = power['Machines']['iMac13,2']
        self.assertEqual(sorted(machines), ['GFX0', 'IGPU', 'Vendor10deDevice0fe0', 'Vendor10deDevice11a2',
                                            'Vendor10deDevice11a3'])
        self.assertEqual(machines['GFX0']['control-id'], 17)
        self.assertEqual(machines['IGPU']['control-id'], 16)

    def test_a_codeless_kext_has_no_executable(self):
        for name in self.overrides:
            entry = gmux_overrides.kernel_entry(self.overrides[name])
            self.assertEqual(entry['ExecutablePath'], '')
            self.assertEqual(entry['BundlePath'], name + '.kext')
            self.assertTrue(entry['Enabled'])


class Install(unittest.TestCase):
    def esp(self):
        root = Path(tempfile.mkdtemp())
        (root / 'EFI/OC/Kexts').mkdir(parents=True)
        (root / 'EFI/OC/config.plist').write_bytes(plistlib.dumps({'Kernel': {'Add': []}}))
        return root

    def kernel(self, esp):
        return [k['BundlePath'] for k in plistlib.loads((esp / 'EFI/OC/config.plist').read_bytes())['Kernel']['Add']]

    def test_installs_two_and_adds_two_entries_once(self):
        esp = self.esp()
        self.assertEqual(gmux_overrides.install(esp, TARGET['platform_data'], out=io.StringIO()),
                         ['AGDP-Override.kext', 'AGPM-Override.kext'])
        self.assertEqual(self.kernel(esp), ['AGDP-Override.kext', 'AGPM-Override.kext'])
        gmux_overrides.install(esp, TARGET['platform_data'], out=io.StringIO())
        self.assertEqual(self.kernel(esp), ['AGDP-Override.kext', 'AGPM-Override.kext'])
        for name in self.kernel(esp):
            info = plistlib.loads((esp / 'EFI/OC/Kexts' / name / 'Contents/Info.plist').read_bytes())
            self.assertEqual((info['CFBundlePackageType'], info['CFBundleIdentifier']),
                             ('KEXT', 'com.hao.gmux.' + name[:-5]))

    def test_a_driver_this_image_does_not_carry_is_left_out_and_named(self):
        # Apple's kexts decide this, not this repository: given the image's System volume the install looks, and an
        # override whose driver bundle is absent is not written and not added.
        system = Path(tempfile.mkdtemp())
        (system / 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/'
                  'AppleGraphicsDevicePolicy.kext').mkdir(parents=True)
        esp = self.esp()
        out = io.StringIO()
        written = gmux_overrides.install(esp, TARGET['platform_data'], out=out, system=system)
        self.assertEqual(written, ['AGDP-Override.kext'])
        self.assertEqual(self.kernel(esp), ['AGDP-Override.kext'])
        self.assertIn('AGPM-Override', out.getvalue())
        self.assertIn('no such class in this image', out.getvalue())

    def test_an_image_with_neither_driver_installs_nothing_and_says_which(self):
        system = Path(tempfile.mkdtemp())          # a System volume of a build that dropped both
        esp = self.esp()
        out = io.StringIO()
        self.assertEqual(gmux_overrides.install(esp, TARGET['platform_data'], out=out, system=system), [])
        self.assertEqual(self.kernel(esp), [])
        for driver in ('AppleGraphicsDevicePolicy', 'AppleGraphicsPowerManagement'):
            self.assertIn(driver, out.getvalue())

    def test_without_a_system_volume_nothing_is_claimed_about_the_drivers(self):
        # the check needs the image; without it the plan is the two, as it always was, and no verdict is printed
        self.assertIsNone(gmux_overrides.drivers(None))
        self.assertEqual([why for _, why in gmux_overrides.plan(Path('.'), TARGET['platform_data'])], [None, None])

    def test_each_override_names_the_apple_kext_that_carries_its_class(self):
        paths = {spec['name']: gmux_overrides.override_driver(spec) for spec in gmux_overrides.OVERRIDES}
        self.assertEqual(paths, {
            'AGDP-Override': 'System/Library/Extensions/AppleGraphicsControl.kext/Contents/PlugIns/AppleGraphicsDevicePolicy.kext',
            'AGPM-Override': 'System/Library/Extensions/IOPlatformPluginFamily.kext/Contents/PlugIns/AppleGraphicsPowerManagement.kext'})

    def test_an_esp_with_kexts_from_another_model_installs_nothing(self):
        esp = self.esp()
        self.assertEqual(gmux_overrides.install(esp, {}, out=io.StringIO()), [])
        self.assertEqual(self.kernel(esp), [])

    def test_the_cli_reads_the_target_and_changes_nothing_in_plan(self):
        esp = self.esp()
        before = (esp / 'EFI/OC/config.plist').read_bytes()
        target = str(TOP / 'pipeline/targets/imac132.json')
        out = subprocess.run([sys.executable, '-I', str(SRC / 'gmux_overrides.py'), 'plan', '--esp', str(esp),
                              '--target', target], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(len([l for l in out.stdout.splitlines() if l.endswith('install')]), 2)
        self.assertEqual(before, (esp / 'EFI/OC/config.plist').read_bytes())
        out = subprocess.run([sys.executable, '-I', str(SRC / 'gmux_overrides.py'), 'install', '--esp', str(esp),
                              '--target', target], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('Kernel.Add', out.stdout)

    def test_apply_sh_installs_into_the_esp_it_is_given(self):
        # apply.sh in the shape the runner calls it: ESP and HAO_TARGET_DATA in the environment, SYS optional
        esp = self.esp()
        # HAO_TARGET_DATA is the target's platform_data alone (docs/layout.md), which is what the runner exports
        data = Path(tempfile.mkdtemp()) / 'platform_data.json'
        data.write_text(json.dumps(TARGET['platform_data']))
        env = dict(os.environ, ESP=str(esp), HAO_TARGET_DATA=str(data), OCLP_PYTHON=sys.executable)
        env.pop('SYS', None)
        run = subprocess.run(['sh', str(PATCH / 'apply.sh')], env=env, capture_output=True, text=True,
                             cwd=str(PATCH))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.kernel(esp), ['AGDP-Override.kext', 'AGPM-Override.kext'])


class Target(unittest.TestCase):
    def test_the_target_is_this_mac(self):
        self.assertEqual(TARGET['board_id'], 'Mac-FC02E91DDD3FA6A4')
        self.assertEqual(TARGET['model'], 'iMac13,2')
        self.assertIn('0x0166', TARGET['gpu'])       # Intel HD 4000
        self.assertIn('0x0fd5', TARGET['gpu'])       # the Kepler OCLP's rows carry
        self.assertIn('2560x1440', TARGET['facts']['note'])
        self.assertIn('1 TB 3.5-inch HDD', TARGET['facts']['note'])
        self.assertEqual(TARGET['oclp_hardware_profile']['model'], 'iMac13,2')
        self.assertEqual(TARGET['oclp_hardware_profile']['board_id'], 'Mac-FC02E91DDD3FA6A4')
        # nothing about this machine was read off it: no ioreg, no sysctl, no iMac13,2 ESP
        self.assertIn('NOT RECORDED', TARGET['oclp_hardware_profile']['sources']['cpu.name, cpu.leafs, cpu.flags, pci'])
        self.assertEqual(TARGET['platform_data']['gmux']['renamed_in'],
                         ['AppleGraphicsDevicePolicy', 'AppleGraphicsPowerManagement'])
        self.assertEqual(TARGET['platform_data']['model_gates'], {})

    def test_the_profile_names_the_same_mac_and_selects_kepler(self):
        profile = json.loads((TOP / 'tools/oclp-hardware/profiles/imac132.json').read_text())
        self.assertEqual(profile['model'], TARGET['model'])
        self.assertIn('Nvidia Kepler', profile['patchset_order'])
        self.assertIn('Intel Ivy Bridge', profile['patchset_order'])

    def test_the_pack_is_unproven(self):
        pack = json.loads((TOP / 'packs/imac132.json').read_text())
        self.assertEqual(pack['detect']['board_ids'], ['Mac-FC02E91DDD3FA6A4'])
        self.assertEqual(pack['proven_on'], [])


if __name__ == '__main__':
    unittest.main()
