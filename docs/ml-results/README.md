# Synthetic ML findings and error graphs

[Open the eight-page results PDF](Colorimetry_ML_Error_Graphs.pdf), with the perturbation experiments grouped before the learning curves, followed by the model-selection diagram and image examples. [The plain-language guide](../../ML_EXPLAINED.md) contains worked examples and a glossary.

## Prediction results

The saved random forests were evaluated on 60 held-out synthetic images each. Hardness MAE was 10.50 ppm and chlorine MAE was 4.58 ppm. Their RMSE values were 13.67 and 5.89 ppm respectively. MAE describes average absolute error, while RMSE gives larger errors greater influence. Lower is better for both metrics.

Ridge regression was compared with the forest on validation samples, and the forest had lower MAE for both indicators. Only the winning method was refitted on all 240 development images and evaluated on the final test set. `prediction_accuracy.png` plots those final forest predictions.

## Sensitivity experiments

The saved models stayed fixed. The original 60 held-out images for each indicator received added brightness, noise or colour shifts, with their synthetic ppm labels kept fixed. Baseline errors were recomputed from the stored image bytes and checked against the saved reports.

| Change applied | Hardness MAE | Chlorine MAE |
|---|---:|---:|
| Original images | 10.50 ppm | 4.58 ppm |
| 30% darker | 16.82 ppm | 16.67 ppm |
| 30% brighter | 18.46 ppm | 27.46 ppm |
| Added pixel noise SD 40 | 11.58 ppm | 4.77 ppm |
| Red +20 / blue -20 | 89.89 ppm | 7.42 ppm |

Brightness and colour balance affected performance substantially in this experiment. Independent pixel noise had a smaller effect. Median sampling over many pixels is one plausible explanation for the noise behaviour, but an ablation experiment would be needed to isolate that cause.

The brightness test multiplies encoded RGB values by gains from 0.5 to 1.5. The noise test adds Gaussian fluctuations at SD 0, 2, 5, 10, 20 and 40 RGB units, with three noise draws at each level. The colour-shift test adds `[s, 0, -s]` at offsets from -20 to +20. Every transform clips pixels to 0-255. These probes have not been calibrated to real camera behaviour.

The shaded noise bands show the range over three draws. They are not confidence intervals. The experiments reuse the same synthetic holdout for diagnostic probes, so future tuning based on them requires another final evaluation. Errors on real strips remain to be measured.

## White vignette experiment

`white_vignette_sensitivity.png` tests a deterministic radial fade towards white on the existing saved forests and the original 60 held-out images per indicator. Six corner-blend strengths are evaluated at 0, 10, 25, 50, 75 and 100 percent. The centre is minimally affected, with the white blend increasing quadratically towards the edges. At 100 percent the corners are white. The original central-half sampler and concentration labels are retained.

| White vignette strength | Hardness MAE | Chlorine MAE |
|---|---:|---:|
| 0% | 10.50 ppm | 4.58 ppm |
| 25% | 8.63 ppm | 6.11 ppm |
| 50% | 11.44 ppm | 8.94 ppm |
| 100% | 20.54 ppm | 16.34 ppm |

Hardness error falls at mild strengths before increasing at stronger whitening. Chlorine error rises across the tested strengths. The perturbation is defined in encoded RGB and has not been calibrated to a physical imaging system. The sampler uses central pixels, so the heavily altered edge pixels do not contribute directly to the colour estimate.

The transform uses normalised coordinates `u,v` in `[-1,1]`, `alpha = strength/100 * (u*u + v*v)/2`, and `RGB_out = (1-alpha)*RGB_in + alpha*255`. This is deterministic, so each condition is evaluated once. The zero-strength control reproduces the saved baseline. Raw per-image results, aggregate metrics and model checksums are in the `white_vignette_*` CSV and JSON files. No models are refitted.

## Learning curves and overfitting

`learning_curves.png` compares training and validation MAE as the initial training dataset grows through 30, 60, 120 and 180 images. Related variants remain grouped. The original validation set contains 60 images per indicator. Fresh diagnostic ridge and forest models are fitted at each size over three runs varying the group order and forest seed. The final 60 test images are excluded from this experiment, and saved models are not replaced.

At 180 training images, mean errors across the diagnostic runs were:

| Method | Hardness training / validation MAE | Chlorine training / validation MAE |
|---|---:|---:|
| Ridge | 16.14 / 23.73 ppm | 4.75 / 6.60 ppm |
| Forest | 4.40 / 11.08 ppm | 2.10 / 5.74 ppm |

Both methods fit training data better than validation data. The forest's validation error generally falls as more training data is included. A gap remains. These curves provide evidence about generalisation within this synthetic setup, without establishing that overfitting has been eliminated. A Pareto frontier would require a separate multi-objective measurement such as error versus runtime.

## Remaining comparisons

Compare the learned estimator with nearest-reference matching and direct interpolation. Evaluate low-concentration and endpoint behaviour explicitly. When independent real samples become available, test the same feature and training workflow on those samples, with specimen or session grouping and known concentration provenance.

## Reproduce

From the repository root, using Python 3.11:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements-analysis.txt
.venv/Scripts/python backend/prepare_demo.py
.venv/Scripts/python backend/analyse_robustness.py data/santevation.sqlite
.venv/Scripts/python backend/analyse_learning.py data/santevation.sqlite
.venv/Scripts/python backend/analyse_white_vignette.py data/santevation.sqlite
```

`robustness_metrics.csv` contains each sensitivity condition and noise draw. `held_out_predictions.csv` contains assigned ppm and predicted ppm for every baseline test sample. `learning_curve_metrics.csv` contains the training and validation scores for each size and repeat. JSON files record experiment settings and source run IDs. Regenerating the demo creates new run IDs, while the fixed-seed numerical results should agree within floating-point tolerance with the recorded environment.
