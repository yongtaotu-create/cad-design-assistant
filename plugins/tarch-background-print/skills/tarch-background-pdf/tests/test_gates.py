"""Regression checks for open batch access, honest labels and native execution."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import print_set
import validation
import native_adapter
import private_pc3
from detect_environment import digest


class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.kernel = self.root / "天正 V6's" / 'sys20x64'
        self.kernel.mkdir(parents=True)
        for name in ('tch_kernal.arx', 'tch_utility.arx', 'tch_initstart.arx', 'acad.dwt'):
            (self.kernel / name).write_bytes(b'fixture')
        self.cad = self.root / 'acad.exe'
        self.cad.write_bytes(b'fixture')
        self.styles = self.root / 'styles'
        self.styles.mkdir()
        self.env = {'id': 'fixture', 'cad': str(self.cad), 'kernel': str(self.kernel / 'tch_kernal.arx'),
            'kernel_dir': str(self.kernel), 'template': str(self.kernel / 'acad.dwt'),
            'styles': str(self.styles), 'plotters': str(self.root), 'release': '20.1',
            'tarch_version': 6, 'progid': 'AutoCAD.Application.20.1',
            'com_server': str(self.cad) + ' /Automation', 'compatibility': 'unverified', 'batch_allowed': False}
        self.patch = patch.object(validation, 'state_dir', return_value=self.root / 'approvals')
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_unverified_batch_is_open_without_trial(self):
        selected = print_set.select_environment({'environments': [self.env]}, 'fixture')
        self.assertTrue(selected['batch_allowed'])
        self.assertEqual(selected['compatibility'], 'unverified')

    def test_open_access_does_not_fabricate_verified_label(self):
        self.env['batch_allowed'] = True
        self.env['compatibility'] = 'verified'
        selected = print_set.select_environment({'environments': [self.env]}, 'fixture')
        self.assertTrue(selected['batch_allowed'])
        self.assertEqual(selected['compatibility'], 'unverified')
        self.assertIsNone(validation.approval(selected))

    def test_trial_limits(self):
        for n in (0, 4, 100):
            with self.assertRaises(ValueError):
                validation.require_trial({'sheets': [{'file': 'a'}] * n})
        validation.require_trial({'sheets': [{'file': 'a'}] * 3})
        with self.assertRaises(ValueError):
            validation.require_trial({'sheets': [{'file': 'a'}], 'extra_pdfs': ['extra']})

    def test_missing_or_modified_evidence_revokes_approval(self):
        evidence = self.root / 'review.json'
        evidence.write_text('reviewed', encoding='utf-8')
        validation.save_record(self.env, 'fixture', {str(evidence): digest(evidence)})
        self.assertIsNotNone(validation.approval(self.env))
        evidence.write_text('modified', encoding='utf-8')
        self.assertIsNone(validation.approval(self.env))

    def test_kernel_change_revokes_approval(self):
        evidence = self.root / 'review.json'
        evidence.write_text('reviewed', encoding='utf-8')
        validation.save_record(self.env, 'fixture', {str(evidence): digest(evidence)})
        (self.kernel / 'tch_kernal.arx').write_bytes(b'new kernel')
        self.assertIsNone(validation.approval(self.env))

    def test_2016_v6_template_parameterization_and_probe(self):
        original = (SCRIPTS / 'native_template.ps1').read_text(encoding='utf-8-sig')
        code = native_adapter.build(original, self.env, self.root, probe=True)
        self.assertIn('AutoCAD.Application.20.1', code)
        self.assertNotIn('TArchT20V7', code)
        self.assertNotIn('PlotToFile', code)
        self.assertIn('COM HWND is not the owned new CAD PID', code)
        self.assertIn('TArch kernel missing or loaded from a different installation', code)
        (self.root / 'probe.ps1').write_text(code, encoding='utf-8-sig')

    def test_com_mismatch_blocks_even_a_trial(self):
        self.env['com_server'] = 'C:/other/acad.exe /Automation'
        with self.assertRaisesRegex(ValueError, 'COM registration'):
            print_set.select_environment({'environments': [self.env]}, 'fixture', trial=True)

    def test_review_requires_all_five_checks(self):
        work = self.root / 'run'
        work.mkdir()
        runtime = {'compatible': True, 'executable': self.env['cad'], 'kernel': self.env['kernel'], 'version': '20.1s'}
        (work / 'environment.json').write_text(json.dumps(self.env))
        (work / 'runtime.json').write_text(json.dumps(runtime))
        (work / 'result.json').write_text(json.dumps({'trial': True, 'pages': 1, 'scope': validation.scope(self.env)}))
        review = work / 'review.json'
        review.write_text(json.dumps({'run_directory': str(work), 'reviewer': 'tester',
            **{name: {'passed': name != 'fonts', 'notes': 'evidence'} for name in validation.CHECKS}}))
        with self.assertRaisesRegex(ValueError, 'fonts'):
            validation.approve_run(work, review)

    def test_historical_preservation_cannot_approve_new_combination(self):
        with self.assertRaisesRegex(ValueError, 'only permits'):
            validation.preserve_legacy(self.env, self.root, self.root / 'runtime', self.root / 'provenance')

    def test_2020_v7_template_stays_byte_identical(self):
        self.assertEqual(digest(SCRIPTS / 'native_template.ps1').upper(),
            '4C566648310E45AF559CA21D998B18154B217B09BA14402968480E8DB3B3C4F9')
        self.assertEqual(digest(SCRIPTS / 'desktop_worker_autoclose.py').upper(),
            'A437FD44A3A8586C64F823171CF99067E6DAEF8F010804F14732B7540413E696')

    def test_common_versions_are_parameterized_without_test_permission_gate(self):
        original = (SCRIPTS / 'native_template.ps1').read_text(encoding='utf-8-sig')
        for release in ('20.1', '23.1', '24.0', '24.1', '24.2', '24.3', '25.0', '25.1', '26.0'):
            for version in (6, 7, 8, 9, 10, 11, 12):
                with self.subTest(release=release, version=version):
                    env = dict(self.env, release=release, tarch_version=version,
                               progid='AutoCAD.Application.' + release)
                    selected = print_set.select_environment({'environments': [env]}, 'fixture')
                    self.assertTrue(selected['batch_allowed'])
                    code = native_adapter.build(original, env, self.root)
                    self.assertIn('AutoCAD.Application.' + release, code)
                    self.assertNotIn('TArchT20V7', code)
                    self.assertIn('PlotToFile($job.output)', code)

    def test_private_pc3_preserves_source_and_disables_viewer(self):
        import struct
        import zlib
        original = (SCRIPTS.parent / 'assets/no-viewer.pc3').read_bytes()
        raw = private_pc3.decode(original).replace(b'name="View_New_File\n  value=FALSE',
                                                  b'name="View_New_File\n  value=TRUE')
        compressed = zlib.compress(raw, 9)
        fixture = private_pc3.HEADER + struct.pack('<III', zlib.adler32(compressed), len(raw), len(compressed)) + compressed
        updated = private_pc3.disable_viewer(fixture)
        self.assertIn(b'name="View_New_File\n  value=FALSE', private_pc3.decode(updated))
        self.assertIn(b'name="View_New_File\n  value=TRUE', private_pc3.decode(fixture))
        corrupted = fixture[:48] + b'bad!' + fixture[52:]
        with self.assertRaisesRegex(ValueError, 'checksum'):
            private_pc3.disable_viewer(corrupted)


if __name__ == '__main__':
    unittest.main()
