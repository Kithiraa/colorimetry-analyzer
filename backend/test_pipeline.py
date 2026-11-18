import tempfile
import unittest
from pathlib import Path
import csv
import numpy as np
from PIL import Image
from colorimetry_ml import generate_synthetic, train, predict, read_dataset, extract_features


class PipelineTests(unittest.TestCase):
    def test_training_and_serialisation(self):
        import joblib
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = generate_synthetic(root/'data', groups_per_indicator=30, variants=2)
            for indicator in ('hardness', 'chlorine'):
                bundle = train(manifest, indicator, root/'models')
                report = bundle['report']
                groups = {name: set(ids) for name, ids in report['split_groups'].items()}
                self.assertFalse(groups['training'] & groups['test'])
                self.assertFalse(groups['validation'] & groups['test'])
                self.assertFalse(groups['training'] & groups['validation'])
                self.assertEqual(len(set.union(*groups.values())), 30)
                self.assertLess(report['held_out_mae_ppm'], report['mean_baseline_mae_ppm'])
                image = root/'data'/'images'/f'{indicator}-base-0000-v0.png'
                before = predict(bundle, image)
                after = predict(joblib.load(root/'models'/f'{indicator}.joblib'), image)
                self.assertAlmostEqual(before['predicted_ppm'], after['predicted_ppm'], places=10)
                self.assertEqual(before['warnings'], after['warnings'])
                self.assertTrue(np.isfinite(before['predicted_ppm']))
                self.assertTrue(before['warnings'])

    def test_pale_pixels_and_roi(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'white.png'
            Image.new('RGB', (20, 20), (245, 240, 230)).save(path)
            features = extract_features(path, (2, 2, 10, 10))
            np.testing.assert_allclose(features[:3], np.array([245, 240, 230])/255)
            with self.assertRaises(ValueError):
                extract_features(path, (18, 0, 10, 10))

    def test_transparent_image_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'empty.png'
            Image.new('RGBA', (20, 20), (0, 0, 0, 0)).save(path)
            with self.assertRaises(ValueError):
                extract_features(path)

    def test_leaking_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = generate_synthetic(Path(directory)/'data', groups_per_indicator=15, variants=1)
            with manifest.open(newline='', encoding='utf-8') as file:
                rows = list(csv.DictReader(file))
            rows[1]['image'] = rows[0]['image']
            with manifest.open('w', newline='', encoding='utf-8') as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, 'leakage'):
                read_dataset(manifest, 'hardness')

    def test_notebook_code_runs(self):
        # Execute all ordinary code cells, skipping only Colab's installation magic.
        import json
        notebook = json.loads((Path(__file__).resolve().parent.parent/'notebooks'/'Santevation_Colorimetry_Training.ipynb').read_text(encoding='utf-8'))
        import os
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                scope = {}
                for cell in notebook['cells']:
                    source = ''.join(cell['source'])
                    if cell['cell_type'] == 'code' and '%pip' not in source:
                        # IPython display is presentation only; available in Colab.
                        source = source.replace('from IPython.display import display', 'display = lambda value: None')
                        exec(compile(source, '<notebook-cell>', 'exec'), scope)
            finally:
                os.chdir(previous)


if __name__ == '__main__':
    unittest.main()
