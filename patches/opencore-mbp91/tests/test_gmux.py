"""The GMUX overrides: the rows are OCLP's, the plists rebuild from them, install is idempotent and gated on the
NVIDIA driver.

python3.14 -I -B -m unittest discover -s patches/opencore-mbp91/tests
"""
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
TARGET = json.loads((TOP / 'pipeline/targets/mbp91.json').read_text())
DATA = SRC / 'gmux'
# OCLP 3.0.0-rc.5's payload plists, when the caller has a checkout; the rows and every fixed key are compared with
# them. Not required: the JSON in src/gmux is the data the build reads.
OCLP_PAYLOADS = os.environ.get('HAO_OCLP_PAYLOADS')

sys.path.insert(0, str(SRC))
import gmux_overrides  # noqa: E402


def payload_personality(plist, personality):
    path = Path(OCLP_PAYLOADS) / 'Kexts/Plists' / plist / 'Info.plist'
    return plistlib.loads(path.read_bytes())['IOKitPersonalities'][personality]


class Rows(unittest.TestCase):
    def test_every_row_is_for_this_model(self):
        for name in ('AppleMuxControl.json', 'AppleGraphicsDevicePolicy.json', 'AppleGraphicsPowerManagement.json'):
            rows = json.loads((DATA / name).read_text())
            self.assertEqual(rows['key'], 'MacBookPro9,1', name)
            self.assertTrue(rows['fixed']['CFBundleIdentifier'].startswith('com.apple.'), name)

    def test_the_target_names_the_model(self):
        self.assertEqual(TARGET['platform_data']['gmux']['model'], 'MacBookPro9,1')
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            self.assertEqual(override.rows['key'], TARGET['model'])

    def test_no_target_data_no_overrides(self):
        self.assertEqual(gmux_overrides.overrides({}), [])
        self.assertEqual(gmux_overrides.overrides(None), [])
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'note': 'no model'}})   # a model is never guessed
        with self.assertRaises(ValueError):
            gmux_overrides.overrides({'gmux': {'model': 'MacBookPro9,2'}})   # rows of another Mac

    @unittest.skipUnless(OCLP_PAYLOADS, 'set HAO_OCLP_PAYLOADS (an OCLP checkout with payloads/)')
    def test_the_rows_are_oclps(self):
        for override in gmux_overrides.overrides(TARGET['platform_data']):
            rows = override.rows
            source = payload_personality(rows['plist'].split('/')[-2], rows['personality'])
            for key, value in rows['fixed'].items():
                self.assertEqual(source[key], value, f'{rows["plist"]}: {key}')
            self.assertEqual(source[rows['table']][rows['key']],
                             rows['row'] if rows['row'] is not None else rows['config'], rows['plist'])
            if isinstance(rows['config'], dict) and rows['row'] is not None:
                self.assertEqual(source[rows['row']], rows['config'], rows['plist'])
            self.assertEqual(set(rows['fixed']), {k for k in source if k != rows['table'] and not k.startswith('Config')})


class Plists(unittest.TestCase):
    def setUp(self):
        self.overrides = {o.name: o for o in gmux_overrides.overrides(TARGET['platform_data'])}

    def test_our_identifiers_and_apples_class(self):
        for name, override in self.overrides.items():
            plist = override.info_plist()
            self.assertEqual(plist['CFBundleIdentifier'], 'com.hao.gmux.' + name)
            self.assertEqual(list(plist['IOKitPersonalities']), [override.rows['personality']])
            self.assertEqual(plist['OSBundleRequired'], 'Root')

    def test_the_mux_carries_its_configuration_and_the_row(self):
        personality = self.overrides['AMC-Override'].personality()
        self.assertEqual(personality['ConfigMap'], {'MacBookPro9,1': 'Config4'})
        self.assertEqual(personality['FBDriver0'], 'AppleIntelFramebuffer')     # Config4's fields, not Default's
        self.assertEqual(personality['FBDriver1'], 'NVDA')
        self.assertEqual((personality['NumberFramebuffers0'], personality['NumberFramebuffers1']), (1, 4))
        self.assertEqual(personality['Policy'], 48)

    def test_the_policy_keeps_apples_none_and_the_power_table_both_gpus(self):
        self.assertEqual(self.overrides['AGDP-Override'].personality()['ConfigMap'], {'MacBookPro9,1': 'none'})
        machines = self.overrides['AGPM-Override'].personality()['Machines']
        self.assertEqual(sorted(machines['MacBookPro9,1']), ['GFX0', 'IGPU'])
        self.assertEqual(machines['MacBookPro9,1']['GFX0']['control-id'], 17)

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
        self.assertEqual(gmux_overrides.install(esp, TARGET['platform_data'], out=open(os.devnull, 'w')),
                         ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        gmux_overrides.install(esp, TARGET['platform_data'], out=open(os.devnull, 'w'))
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'])
        for name in self.kernel(esp):
            info = plistlib.loads((esp / 'EFI/OC/Kexts' / name / 'Contents/Info.plist').read_bytes())
            self.assertEqual(info['CFBundlePackageType'], 'KEXT')

    def test_without_the_nvidia_driver_the_mux_and_power_tables_only(self):
        esp = self.esp(nvidia=False)
        gmux_overrides.install(esp, TARGET['platform_data'], out=open(os.devnull, 'w'))
        self.assertEqual(self.kernel(esp), ['AMC-Override.kext', 'AGPM-Override.kext'])

    def test_an_esp_with_kexts_from_another_model_installs_nothing(self):
        esp = self.esp()
        self.assertEqual(gmux_overrides.install(esp, {}, out=open(os.devnull, 'w')), [])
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
