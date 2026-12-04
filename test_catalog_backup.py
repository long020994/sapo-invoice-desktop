import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from catalog_backup import backup_catalog


class BackupTests(unittest.TestCase):
    def test_snapshot_preserves_raw_fields_and_old_local_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'catalog.json'
            old = [{'variant_id': 1, 'name': 'old'}]
            path.write_text(json.dumps(old), encoding='utf-8')
            raw = [{'id': 10, 'name': 'new', 'custom_field': 'kept',
                    'variants': [{'id': 1, 'sku': '14455'}]}]
            with patch('catalog_backup.sapo_direct.SapoApiClient'), patch(
                'catalog_backup.sapo_direct.download_products', return_value=raw
            ):
                status = backup_catalog({}, path, folder)
            self.assertTrue(status['applied'])
            self.assertEqual(json.loads(Path(status['snapshot']).read_text(encoding='utf-8')), raw)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))[0]['sku'], '14455')
            previous = next((Path(folder) / 'backups').glob('local-*.json'))
            self.assertEqual(json.loads(previous.read_text(encoding='utf-8')), old)

    def test_download_failure_preserves_local_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'catalog.json'
            path.write_text('[{"name":"keep"}]', encoding='utf-8')
            with patch('catalog_backup.sapo_direct.SapoApiClient'), patch(
                'catalog_backup.sapo_direct.download_products', side_effect=OSError('offline')
            ), self.assertRaises(OSError):
                backup_catalog({}, path, folder)
            self.assertEqual(path.read_text(encoding='utf-8'), '[{"name":"keep"}]')
