import csv
import tempfile
import unittest
from pathlib import Path
from colorimetry_ml import generate_synthetic
from dataset_store import (init_database, create_dataset, import_manifest, inventory, connection,
                           train_from_database, predict_from_database, backup_database, start_fresh)


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.manifest = generate_synthetic(self.root/'data', groups_per_indicator=15, variants=2)
        self.database = self.root/'samples.sqlite'
        self.dataset = create_dataset(self.database, 'Test synthetic collection')
        self.assertEqual(import_manifest(self.database, self.dataset, self.manifest), 60)

    def test_import_is_idempotent(self):
        self.assertEqual(import_manifest(self.database, self.dataset, self.manifest), 0)
        self.assertEqual(inventory(self.database)['datasets'][0]['samples'], 60)
        with connection(self.database) as conn:
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_conflicting_import_rolls_back(self):
        with self.manifest.open(newline='', encoding='utf-8') as file:
            rows = list(csv.DictReader(file))
        rows[-1]['ppm'] = -10
        invalid = self.manifest.parent/'invalid.csv'
        with invalid.open('w', newline='', encoding='utf-8') as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        target = create_dataset(self.database, 'Transactional import target')
        with self.assertRaises(ValueError):
            import_manifest(self.database, target, invalid)
        self.assertEqual(inventory(self.database)['datasets'][0]['samples'], 60)
        self.assertEqual(next(d for d in inventory(self.database)['datasets'] if d['id']==target)['samples'], 0)

    def test_real_and_synthetic_are_separate(self):
        real = create_dataset(self.database, 'Real collection', 'real')
        with self.assertRaises(ValueError):
            import_manifest(self.database, real, self.manifest)
        self.assertEqual(next(d for d in inventory(self.database)['datasets'] if d['id']==real)['samples'], 0)

    def test_transfer_training_and_reset(self):
        first = train_from_database(self.database, self.dataset, 'chlorine')
        image = self.manifest.parent/'images/chlorine-base-0005-v0.png'
        before = predict_from_database(self.database, first['run_id'], image)
        transferred = backup_database(self.database, self.root/'transferred.sqlite')
        with self.assertRaises(ValueError):
            backup_database(self.database, transferred)
        after = predict_from_database(transferred, first['run_id'], image)
        self.assertAlmostEqual(before['predicted_ppm'], after['predicted_ppm'], places=10)
        # Move source images away: training must work solely from the database bytes.
        self.manifest.parent.rename(self.root/'original_files_unavailable')
        second = train_from_database(transferred, self.dataset, 'hardness')
        self.assertEqual(second['report']['rows'], 30)
        with connection(transferred) as conn:
            snapshots = conn.execute('SELECT count(*) FROM run_samples WHERE run_id=?', (second['run_id'],)).fetchone()[0]
            self.assertEqual(snapshots, 30)
        other = create_dataset(transferred, 'Other collection')
        fresh = start_fresh(transferred, self.dataset, 'Fresh collection')
        collections = {d['id']:d for d in inventory(transferred)['datasets']}
        self.assertEqual(collections[self.dataset]['status'], 'archived')
        self.assertEqual(collections[self.dataset]['samples'], 60)
        self.assertEqual(collections[fresh]['samples'], 0)
        self.assertEqual(collections[other]['status'], 'active')
        with self.assertRaisesRegex(ValueError, 'archived'):
            predict_from_database(transferred, first['run_id'], self.root/'original_files_unavailable/images/chlorine-base-0005-v0.png')
        with self.assertRaises(ValueError):
            train_from_database(transferred, fresh, 'chlorine')
        self.assertEqual(inventory(transferred)['training_runs'][-1]['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
