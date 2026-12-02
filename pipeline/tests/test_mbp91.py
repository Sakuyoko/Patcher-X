"""The MacBookPro9,1 image: its target, OCLP hardware profile, pack, profile, set, assembly and the GMUX overrides,
generated and planned.

python3.14 -I -B -m unittest discover -s pipeline/tests -k mbp91"""
import contextlib
import io
import json
from pathlib import Path
import runpy
import unittest

TOP = Path(__file__).resolve().parents[2]
P = runpy.run_path(str(TOP / 'pipeline' / 'patches.py'))
TARGET = TOP / 'pipeline' / 'targets' / 'mbp91.json'
TARGET_92 = TOP / 'pipeline' / 'targets' / 'mbp92.json'
PROFILE = TOP / 'pipeline' / 'profiles' / 'mbp91-beta-v0.0.1.json'
SET = TOP / 'pipeline' / 'sets' / 'mbp91-beta-v0.0.1.txt'
ASSEMBLY = TOP / 'pipeline' / 'assemblies' / 'mbp91-26B131-beta-v0.0.1.json'
HARDWARE = TOP / 'tools' / 'oclp-hardware' / 'profiles' / 'mbp91.json'
GMUX = TOP / 'patches' / 'opencore-mbp91' / 'src' / 'gmux'


def load(path):
    return json.loads(Path(path).read_text())


class Target(unittest.TestCase):
    def test_the_machine(self):
        t = load(TARGET)
        self.assertEqual((t['model'], t['board_id']), ('MacBookPro9,1', 'Mac-4B7AC7E43945597E'))
        self.assertEqual(t['oclp_hardware_profile']['model'], t['model'])
        pci = {p['name']: p for p in t['oclp_hardware_profile']['pci']}
        self.assertEqual((pci['IGPU']['device_id'], pci['IGPU']['class_code']), ('0x0166', '0x030000'))
        self.assertEqual((pci['GFX0']['device_id'], pci['GFX0']['vendor_id']), ('0x0fd5', '0x10de'))
        self.assertEqual(pci['HDAU']['device_id'], '0x0e1b')          # the 650M's HDMI audio function
        self.assertEqual(pci['ARPT']['device_id'], '0x4331')          # the stock BCM4331, as Apple shipped it
        self.assertEqual(len(t['facts']['gpu']), 2)

    def test_the_cpu_is_the_ivy_bridge_quad(self):
        t = load(TARGET)
        cpu = load(TARGET)['oclp_hardware_profile']['cpu']
        self.assertIn('i7-3615QM', cpu['name'])
        for flag in ('SSE4.2', 'POPCNT', 'AVX1.0', 'F16C'):
            self.assertIn(flag, cpu['flags'])
        self.assertNotIn('AVX2', cpu['flags'])          # no 27.x Metal path keys off it on this CPU

    def test_its_platform_data_is_what_the_recipes_read(self):
        data = load(TARGET)['platform_data']
        self.assertEqual(data['gmux']['model'], 'MacBookPro9,1')
        self.assertEqual(data['model_gates']['renamed'], 'NacBookPro9,1')
        self.assertTrue(data['mediaanalysisd_off'])
        # every reason the model adds is for an element this image has, and says where it comes from: the three
        # overrides from this fork's recipe, the Wi-Fi and revblock entries from OCLP's own build decisions
        for element, reason in data['opencore_reasons'].items():
            self.assertTrue(reason.strip(), element)
            self.assertTrue('opencore-mbp91' in reason or 'OCLP' in reason, element)
            if element.startswith('kext:') and element.endswith('-Override.kext'):
                self.assertIn('opencore-mbp91', reason, element)

    def test_9_2_is_unchanged(self):
        a, b = load(TARGET), load(TARGET_92)
        self.assertEqual((a['board_id'] == b['board_id'], a['model'] == b['model']), (False, False))
        self.assertNotIn('gmux', b['platform_data'])                  # one GPU: nothing to switch


class Hardware(unittest.TestCase):
    def test_oclp_selects_ten_sets_including_kepler(self):
        h, target = load(HARDWARE), load(TARGET)
        self.assertEqual(h['model'], 'MacBookPro9,1')
        self.assertEqual(h['patchset_order'], target['oclp_hardware_profile']['oclp_patch_sets_record'])
        self.assertIn('Nvidia Kepler', h['patchset_order'])
        self.assertEqual(set(h['patches']), set(h['patchset_order']))
        self.assertEqual(set(P['oclp_patchsets'](str(TARGET))), set(h['patchset_order']))

    def test_every_entry_names_a_donor_that_is_on_the_map(self):
        h = load(HARDWARE)
        self.assertTrue(h['entries'])
        for e in h['entries']:
            self.assertIn(e['patch'], h['patchset_order'])
            self.assertEqual(e['support_package_relative_path'], e['source_version'] + e['destination'])
            self.assertTrue(e['destination'].startswith('/System/') or e['destination'].startswith('/usr/'))
        self.assertEqual({e['operation'] for e in h['entries']}, {'Overwrite System Volume', 'Merge System Volume'})
        self.assertEqual(h['donor_policy']['build'], '25G332')       # the legacy Intel ABI donor, never the target OS

    def test_the_kepler_drivers_are_the_set_that_needs_the_gmux_overrides(self):
        entries = {e['destination'].split('/')[-1]: e for e in load(HARDWARE)['entries'] if e['patch'] == 'Nvidia Kepler'}
        for kext in ('GeForce.kext', 'NVDAGK100Hal.kext', 'NVDAResman.kext', 'NVDAStartup.kext'):
            self.assertTrue(entries[kext]['source_version'].startswith('12.0 Beta 6'), kext)   # Catalina's Kepler drivers
        self.assertIn('/System/Library/Extensions/GeForceMTLDriver.bundle', {e['destination'] for e in entries.values()})


class Packs(unittest.TestCase):
    def test_the_model_pack_is_detected_by_its_board(self):
        packs = P['load_packs']()
        self.assertEqual(P['detect_packs'](TARGET, packs),
                         ['audio-modern', 'base', 'intel-hd4000', 'mbp91', 'metal-3802', 'wifi-broadcom-modern'])
        self.assertEqual(packs['mbp91']['recipes'], ['golden-gate-model-gates-mbp91', 'opencore-mbp91'])
        self.assertEqual(packs['mbp91']['detect'], {'board_ids': ['Mac-4B7AC7E43945597E']})

    def test_the_9_2_pack_still_holds_only_the_9_2(self):
        packs = P['load_packs']()
        owner = {r: n for n, p in packs.items() for r in p.get('recipes', [])}
        self.assertEqual(owner['golden-gate-model-gates-mbp91'], 'mbp91')
        self.assertEqual(owner['opencore-mbp91'], 'mbp91')
        self.assertEqual(owner['golden-gate-model-gates-mbp92'], 'mbp92')
        self.assertEqual(owner['opencore-mbp92'], 'mbp92')


class Profile(unittest.TestCase):
    def test_the_set_is_the_generated_profile(self):
        self.assertEqual(P['generate'](str(PROFILE)), P['names'](str(SET)))
        got = P['generate'](str(PROFILE))
        self.assertEqual(got.index('opencore-mbp91') + 1, got.index('hao-opencore'))
        self.assertNotIn('opencore-mbp92', got)
        self.assertNotIn('golden-gate-model-gates-mbp92', got)

    def test_it_is_beta_v0_0_1_with_this_models_two_recipes(self):
        beta = P['generate'](str(TOP / 'pipeline' / 'profiles' / 'beta-v0.0.1.json'))
        got = P['generate'](str(PROFILE))
        self.assertEqual([n for n in got if n not in ('golden-gate-model-gates-mbp91', 'opencore-mbp91')],
                         [n for n in beta if n not in ('golden-gate-model-gates-mbp92', 'opencore-mbp92')])

    def test_plans_for_the_builds(self):
        with contextlib.redirect_stderr(io.StringIO()):
            rows = P['plan'](str(SET), str(TARGET), '26B131/25G342', locks=None,
                             packs=P['detect_packs'](TARGET, P['load_packs']()), pack_defs=P['load_packs']())
        names = [n for _, n, _ in rows]
        self.assertIn('darwin27-kernel', names)
        self.assertIn('opencore-mbp91', names)
        self.assertLess(names.index('opencore-mbp91'), names.index('hao-opencore'))

    def test_the_assembly(self):
        a = load(ASSEMBLY)
        self.assertEqual((a['target'], a['patch_set'], a['repo']),
                         ('mbp91', 'mbp91-beta-v0.0.1', 'store/images/mbp91-26B131-beta-v0.0.1'))
        self.assertEqual(Path(P['set_path'](a['patch_set'])).resolve(), PROFILE.resolve())
        self.assertIn('hardware', a['inputs'])                       # ten OCLP patch sets: the overlay is needed
        self.assertEqual(a['golden_build'] + '/' + a['donor_build'], '26B131/25G342')


class Wireless(unittest.TestCase):
    def test_the_target_records_the_stock_card(self):
        wireless = load(TARGET)['platform_data']['wireless']
        self.assertEqual(wireless['pci'], '0x14e4:0x4331')          # BCM4331, as Apple shipped it
        self.assertEqual(wireless['oclp_chipset'], 'AirPortBrcm4360')   # OCLP's classification of 0x4331
        self.assertIn('AirPortBrcmNIC_Injector', wireless['driver'])

    def test_the_set_carries_the_whole_stack_the_card_needs(self):
        # OCLP's wireless.py enables these for an AirPortBrcm4360 card (which 0x4331 is); the injector is what gives
        # an 0x4331 a personality in AirPortBrcmNIC, whose own match is 0x43ba/0x43a3/0x43a0 only
        got = P['generate'](str(PROFILE))
        self.assertIn('golden-gate-wifi-compat', got)                # IO80211/WiFiPeerToPeer compat
        reasons = load(TOP / 'patches/hao-opencore/src/config-reasons.json')
        model = load(TARGET)['platform_data']['opencore_reasons']
        for kext in ('IOSkywalkFamily.kext', 'IO80211FamilyLegacy.kext',
                     'IO80211FamilyLegacy.kext/Contents/PlugIns/AirPortBrcmNIC.kext',
                     'AirPortBrcmNIC-Tahoe.kext', 'AirportBrcmFixup.kext',
                     'AirportBrcmFixup.kext/Contents/PlugIns/AirPortBrcmNIC_Injector.kext'):
            self.assertIn('kext:' + kext, dict(reasons, **model), kext)

    def test_the_card_sits_where_the_build_assumes_it_does(self):
        # OCLP's build assumes an Intel laptop's card on RP02, PciRoot(0x0)/Pci(0x1c,0x1)/Pci(0x0,0x0). This model's
        # own PCI inventory has ARPT there, so that assumption is not one this Mac has to be trusted with: it holds.
        pci = {e['name']: e for e in load(TARGET)['oclp_hardware_profile']['pci']}
        wireless = load(TARGET)['platform_data']['wireless']
        card = pci[wireless['acpi_name']]
        self.assertEqual((card['vendor_id'], card['device_id']), tuple(wireless['pci'].split(':')))
        self.assertEqual(card['pci_path'], wireless['pci_path'])
        self.assertIn('/RP02@', card['acpi_path'])
        self.assertEqual(card['pci_path'], 'PciRoot(0x0)/Pci(0x1c,0x1)/Pci(0x0,0x0)')

    def test_the_two_wifi_patch_sets_are_the_modern_ones(self):
        sets = set(load(HARDWARE)['patchset_order'])
        self.assertIn('Modern Wireless Common', sets)                # what OCLP selects for AirPortBrcm4360 on Tahoe
        self.assertNotIn('Legacy Wireless', sets)                    # 0x4331 is not AirPortBrcm4331 in OCLP's tables


class DownstreamChecks(unittest.TestCase):
    """The checks that run after this model's recipes, on the config they produce: hao-opencore's reason and provenance
    audit would stop the build for any enabled kext it cannot account for."""

    def setUp(self):
        import sys
        sys.path.insert(0, str(TOP / 'patches/hao-opencore/src'))
        import config_reasons
        self.cr = config_reasons
        self.data = load(TARGET)['platform_data']

    def test_every_override_has_a_provenance_the_audit_accepts(self):
        prov = dict(load(TOP / 'patches/hao-opencore/src/kext-provenance.json'), **self.data.get('kext_provenance', {}))
        config = {'Kernel': {'Add': [{'BundlePath': k + '.kext', 'Enabled': True}
                                      for k in ('AMC-Override', 'AGDP-Override', 'AGPM-Override')]}}
        self.assertEqual(self.cr.provenance_problems(config, str(TOP / 'patches/opencore-mbp91'), prov), [])
        for name in ('AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'):
            self.assertEqual(prov[name]['kind'], 'hao', name)

    def test_the_os_layer_file_stays_model_neutral(self):
        # the three overrides are this model's: their provenance lives in the target, not in hao-opencore
        layer = load(TOP / 'patches/hao-opencore/src/kext-provenance.json')
        for name in ('AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'):
            self.assertNotIn(name, layer)
            self.assertIn(name, self.data['kext_provenance'])

    def test_every_override_has_a_reason_the_audit_accepts(self):
        rules = self.cr.load_reasons(TOP / 'patches/hao-opencore/src/config-reasons.json', self.data)
        config = {'Kernel': {'Add': [{'BundlePath': k + '.kext', 'Enabled': True}
                                      for k in ('AMC-Override', 'AGDP-Override', 'AGPM-Override')]},
                  'NVRAM': {'WriteFlash': True}}
        self.assertEqual(self.cr.missing(config, rules, self.data), [])


class Declaration(unittest.TestCase):
    """What opencore-mbp91 declares, versus what its hook writes: the materialiser reads the declaration, so a file
    whose bytes the recipe generates on the target must not be declared as a whole file from somewhere else."""

    def entries(self):
        return {f['path']: f for f in load(TOP / 'patches/opencore-mbp91/patch.json')['files']}

    def test_each_plist_is_a_spec_the_target_applies(self):
        # not a whole file: an origin with no row and no source is Deferred by compose() and names a layer that does
        # not carry these bytes (OCLP's ESP has no Override kexts at all)
        for path, entry in self.entries().items():
            self.assertIn('edits', entry, path)
            self.assertNotIn('origin', entry, path)
            spec = load(TOP / 'patches/opencore-mbp91' / entry['edits'])
            self.assertEqual(spec['path'], path)
            self.assertEqual(spec['applied_by'], 'opencore', path)   # made on the target, by the hook
            # the bytes it edits are OCLP's payload plist (the ESP is the OpenCore layer; gmux_overrides.py writes
            # OCLP's file under our bundle identifier), which is what the ledger checks the kind against
            self.assertEqual(spec['origin']['kind'], 'oclp', path)
            self.assertEqual([e['op'] for e in spec['edits']], ['plist.set'], path)

    def test_the_declaration_matches_the_installer(self):
        # the three bundles the hook writes are the three the patch declares, and nothing else
        sys_path = TOP / 'patches/opencore-mbp91/src'
        import sys
        sys.path.insert(0, str(sys_path))
        import gmux_overrides
        written = {'EFI/OC/Kexts/' + o.bundle_path() + '/Contents/Info.plist'
                   for o in gmux_overrides.overrides(load(TARGET)['platform_data'])}
        self.assertEqual(set(self.entries()), written)


class Gmux(unittest.TestCase):
    def test_the_rows_are_for_the_override_plists(self):
        for name in ('AppleMuxControl', 'AppleGraphicsDevicePolicy', 'AppleGraphicsPowerManagement'):
            rows = load(GMUX / (name + '.json'))
            self.assertEqual(rows['personality'], {'AppleGraphicsPowerManagement': 'AGPM'}.get(name, name))
            self.assertEqual(rows['key'], load(TARGET)['model'])

    def test_each_override_has_a_reason(self):
        reasons = load(TARGET)['platform_data']['opencore_reasons']
        for kext in ('AMC-Override.kext', 'AGDP-Override.kext', 'AGPM-Override.kext'):
            self.assertIn('kext:' + kext, reasons)


if __name__ == '__main__':
    unittest.main()
