# Explaining the machine learning work

Personal meeting notes. Results from the synthetic demonstration, checked against the saved test predictions on 19 November 2026.

The worked example and glossary at the end explain the evaluation terms in everyday language. The sensitivity plots under `docs/ml-results/` show what happens when we alter the held-out images after training.

For a short visual version, open [the error graphs PDF](docs/ml-results/Colorimetry_ML_Error_Graphs.pdf). [The experiment findings](docs/ml-results/README.md) explain brightness, noise, colour shifts and training-validation differences.

## A short explanation I can give

> I built a prototype that estimates concentration from the colour of a test pad. I used Python and scikit-learn to train separate random forest models for hardness and chlorine. Because I had limited experimental examples, I generated 600 labelled colour images with small variations and used them to develop the training and testing workflow. A SQLite database saves the images, labels, models and results. I can retrain the same pipeline when real labelled data becomes available.

## What I actually give the model

Each training example has an image and a concentration label, such as 50 ppm chlorine. Python measures the colour in the centre of the image and turns it into nine numbers describing its RGB colour, colour proportions and variation between pixels. The model learns a relationship between these measurements and the ppm labels.

For a new prediction, the model receives those colour measurements without the ppm label. It returns an estimated concentration. The labels are stored separately from the image pixels, so the model cannot read the answer from text in the picture.

## Where the synthetic labels come from

We choose a concentration, calculate its colour from an assumed reference curve, and make a small image with that colour. We add small changes in colour, brightness, shading and pixel noise while retaining the chosen concentration label.

The curve interpolates between the demo reference colours in the existing analyser. Those colours have provisional ppm assignments. Generating more images does not establish whether that curve matches actual chemical strips.

The synthetic experiment therefore checks how well the model learns the colour relationship we supplied. Testing real measurement accuracy requires photographs of independently prepared or measured samples with known concentrations.

## How training and testing differ

There are 300 images for each indicator. These come from 100 base concentrations with three variations each.

| Stage for each indicator | Images | Purpose |
|---|---:|---|
| Initial training | 180 | Fit the candidate models |
| Validation | 60 | Compare the candidates and choose one |
| Final development fit | 240 | Fit the chosen method again using the training and validation examples |
| Held-out test | 60 | Measure the saved model on examples excluded from its fitting |

All three variations of a base sample stay together in one split. This prevents one version being used to train the model while a nearly identical version is used to test it.

Both the training and test images still come from the same generator. Holding them out measures generalisation within that synthetic setup. New cameras, lighting conditions and chemical responses require further evaluation.

## What performance means

The program compares the predicted ppm against the stored label for every test image and calculates the difference. This is an automatic numerical check.

For an illustrative example, an image labelled 50 ppm with a prediction of 57 ppm has an absolute error of 7 ppm. A prediction of 43 ppm also has an absolute error of 7 ppm. We use the size of the difference so overestimates and underestimates cannot cancel each other out.

**Mean absolute error**, abbreviated MAE, is the average of these absolute differences across all the test images. Lower is better. A model can be close to the answer without matching it exactly, so a continuous concentration estimate is evaluated by how far off it is.

## The measured results

Both selected models were random forests. Each was evaluated on 60 held-out synthetic images.

| Test result | Hardness | Chlorine |
|---|---:|---:|
| Average absolute error, MAE | 10.50 ppm | 4.58 ppm |
| Largest absolute error observed | 35.02 ppm | 16.75 ppm |
| Root mean squared error, RMSE | 13.67 ppm | 5.89 ppm |
| Average error from always predicting the development-set mean | 130.56 ppm | 52.22 ppm |

For hardness, the average prediction was 10.50 ppm away from the assigned label. Some predictions were closer and some were further away, with a largest observed error of 35.02 ppm in this test. The same interpretation applies to chlorine.

These values are measured in ppm. A 10.50 ppm average error does not give a percentage accuracy or a guarantee that every reading lies within 10.50 ppm. RMSE is another summary that gives greater influence to the larger errors.

Hardness was generated over 0–500 ppm and chlorine over 0–200 ppm. Their different ranges mean the two absolute errors alone cannot establish which chemical is easier to estimate. This run also held the zero-concentration groups out of fitting, so low-concentration behaviour needs closer examination.

## Why use a random forest

A random forest combines the predictions from many decision trees. Each tree learns rules relating colour measurements to concentration. This prototype uses 160 trees for each indicator.

I compared it with ridge regression, a simpler method that learns a regularised linear relationship. The random forest had the lower validation error for both indicators.

| Validation MAE | Hardness | Chlorine |
|---|---:|---:|
| Ridge regression | 23.73 ppm | 6.60 ppm |
| Random forest | 10.96 ppm | 5.77 ppm |

The separate held-out test then produced the 10.50 ppm and 4.58 ppm errors above. The validation results selected the method. The test results evaluated the selected model.

## What the findings support

The models learned a useful relationship within the generated colour data and performed better than always guessing one average concentration. The workflow also demonstrated saving and reloading a model, training from database records, and transferring the database.

A direct colour-matching or interpolation method is a more relevant additional comparison than the constant-mean baseline. That comparison remains to be run. I have not established that the forest improves on the existing reference matcher, or how accurate it will be on real strips.

The current prototype uses cropped colour patches or selected image regions. The existing frontend provides region selection, while the new Python prediction code still needs an API connection to that interface.

## How I can answer likely questions

**How do you know whether it is right?**

I compare the prediction with the image's assigned concentration and measure the error across held-out examples. For synthetic images, the assigned concentration comes from the generator. For real samples, it must come from experimental preparation or an independent measurement.

**What did the synthetic dataset let you achieve?**

It let me build and test the full data, training, evaluation and model-saving workflow while experimental data was limited. The next dataset can use the same structure.

**What is your AI experience so far?**

My practical experience is with feature extraction, supervised regression, grouped evaluation and model persistence using Python and scikit-learn. I am still developing my knowledge of deep learning and Transformers.

**What would you improve next?**

I would connect prediction to the web analyser, compare against direct colour matching, examine errors across the concentration range, and evaluate on real labelled samples when available.

## Where these numbers come from

The saved SQLite training reports include `test_predictions_csv`, containing the target ppm and predicted ppm for each held-out sample. The MAE, RMSE and largest errors above were recalculated from those predictions. The validation errors are recorded in the same reports. The experiment uses seed 42 and the provisional curves in `backend/colorimetry_ml.py`.

`backend/dataset_store.py` manages sample and model storage. `notebooks/Santevation_Colorimetry_Training.ipynb` demonstrates the workflow. The root README explains how to recreate the synthetic experiment with `backend/prepare_demo.py`.

## A worked example of the error calculations

These three predictions are an invented small example to explain the arithmetic. The experiment results above were calculated from 60 test images for each indicator.

| Known label | Prediction | Signed error | Absolute error | Squared error |
|---:|---:|---:|---:|---:|
| 50 ppm | 55 ppm | +5 ppm | 5 ppm | 25 ppm squared |
| 100 ppm | 95 ppm | -5 ppm | 5 ppm | 25 ppm squared |
| 150 ppm | 170 ppm | +20 ppm | 20 ppm | 400 ppm squared |

**MAE** takes the absolute differences and averages them. Here, `(5 + 5 + 20) / 3 = 10 ppm`. The predictions are 10 ppm away from the labels on average. The full name is **mean absolute error**.

**RMSE** squares each difference, averages the squared differences, then takes a square root. Here, `sqrt((25 + 25 + 400) / 3) = 12.25 ppm`. The 20 ppm mistake contributes much more after squaring. This makes RMSE particularly sensitive to large mistakes.

The largest error in this toy example is 20 ppm. Average error and largest error answer different questions. Neither MAE nor RMSE is a confidence interval around every future prediction.

## How we chose the model

The models learn their internal rules from the initial training examples. We then make predictions on the validation examples and compare each method's MAE. Ridge regression and the random forest each get a validation score. We choose the method with the smaller score separately for each indicator.

The forest won both comparisons in this run. We fit that method again using the combined training and validation examples, then check the saved model on the held-out test examples. Keeping these final examples outside the choice of model gives a separate assessment of its predictions.

The code compares two model families with fixed settings. There was no large search for the best possible tree count or other settings. The test scores do not select the winning method. Repeatedly adjusting the model after looking at the same test scores would eventually use that test set as another development set, so further development needs a fresh final evaluation.

## What the mean-prediction baseline does

Imagine ignoring image colour and always guessing one number. We calculate the average known concentration of the development examples and predict that same number for every test image. That is the mean-prediction baseline.

It is a simple reference point for asking whether the model learned more than a constant guess. Its test MAE was 130.56 ppm for hardness and 52.22 ppm for chlorine. The forests did better in this experiment. Comparing with direct colour matching is a further, stronger check that remains to be run.

## Glossary

| Term | Meaning in this project |
|---|---|
| AI | The broad field of building systems that perform tasks such as pattern recognition. Our implementation uses machine learning. |
| Machine learning or ML | Fitting a mathematical model to examples so it can predict an output from new inputs. |
| Supervised learning | Training with both an input and its known answer. Here that means colour measurements paired with ppm. |
| Regression | Predicting a numerical quantity such as concentration. |
| Classification | Predicting a category. Predicting whether a satellite is drifting or station-keeping would be a different task from our ppm regression. |
| Dataset | A collection of examples used for training or evaluation. |
| Sample | One labelled image region in our dataset. |
| Label or target | The answer attached to a training or test example. Our label is its assigned ppm concentration. |
| Ground truth | The reference answer used to judge a prediction. Here it is an assigned synthetic value. For real samples it needs an experimental basis. |
| Synthetic data | Examples generated by code using stated assumptions. |
| Augmentation or variant | An altered version of a sample, such as a slightly brighter image with the same label. |
| Group | Related examples that must stay together when splitting data. Our three variants share one base group. |
| RGB | The red, green and blue channel values describing a pixel. |
| Feature | An input number calculated from the image, such as median blue intensity. |
| Median | The middle value after sorting numbers. It is less affected by an unusually bright pixel than the ordinary average. |
| Chromaticity | Relative proportions of colour channels. We divide each median RGB channel by the sum of all three. |
| Interquartile range or IQR | The difference between the 75th and 25th percentile. It describes the spread of pixel values in the sampled region. |
| Region of interest or ROI | The selected rectangle containing the coloured pad. |
| Model | The fitted function that turns the colour features into an estimated concentration. |
| Training or fitting | Adjusting the model's internal rules using labelled examples. |
| Training set | The examples initially used to fit each candidate model. |
| Validation set | Separate examples used to choose between candidate methods or settings. |
| Development set | The combined training and validation examples used to fit the chosen final model. |
| Held-out test set | Examples kept outside model fitting and selection, then used to evaluate the saved model. |
| Inference or prediction | Applying a fitted model to a new input without changing its learned rules. |
| Decision tree | A model that makes a sequence of decisions about input features and returns a numerical prediction. |
| Random forest | An ensemble of decision trees whose predictions are averaged. This experiment uses 160 trees per indicator. |
| Ridge regression | A linear regression method with a penalty that discourages excessively large fitted coefficients. |
| Standardisation | Rescaling features using training-set averages and spreads. Our ridge pipeline performs this step. |
| Hyperparameter | A setting chosen before fitting, such as the forest's tree count or ridge penalty strength. |
| Baseline | A reference method against which another model is compared. |
| Mean | The ordinary average, calculated by adding values and dividing by their count. |
| Residual or signed error | Predicted concentration minus the reference concentration. A positive value is an overestimate. |
| Absolute error | The size of a prediction error after ignoring its sign. |
| MAE | Mean absolute error. The average absolute prediction error, reported here in ppm. |
| RMSE | Root mean squared error. A summary in ppm that gives larger mistakes greater influence. |
| Maximum error | The single largest absolute error observed in the evaluated examples. |
| ppm | Parts per million, the concentration unit used for our labels and predictions. |
| Noise | Random variation added to pixel values. |
| Noise standard deviation or SD | The scale of the random noise. A higher value generally creates larger pixel fluctuations. |
| Brightness gain | A multiplier applied to each colour channel. A gain of 1.3 makes pixel values 30% larger before clipping. |
| Clipping | Keeping channel values inside the supported 0 to 255 range. This can lose detail in very bright areas. |
| Colour shift | An adjustment to colour balance. Our test adds an offset to red and subtracts the same offset from blue. |
| Overfitting | Learning training-specific details that do not transfer well to other examples. |
| Data leakage | Letting information from evaluation examples influence fitting or selection, which can make results look overly good. |
| Generalisation | How well a model performs on examples outside those used to fit it. The distribution of those examples matters. |
| Distribution shift | A change between the data used to train a model and the data it encounters later, such as a new camera or lighting condition. |
| Seed | A number controlling random generation so an experiment can be repeated. |
| scikit-learn | The Python library used to fit and evaluate our regression models. |
| Jupyter notebook | A document with executable Python cells, explanations and saved outputs. |
| Google Colab | A hosted environment that can run a Jupyter notebook. |
| SQLite | The local database engine used to save our samples, models and results in one file. |

## How I can read the graphs

For predicted-versus-assigned plots, each point represents one held-out image. The dashed diagonal represents perfect agreement. Points above it are overestimates and points below it are underestimates.

For sensitivity plots, the horizontal axis shows how much we changed the image, and the vertical axis shows average absolute error in ppm. Lower values indicate closer predictions. The original test MAE is marked with a dashed horizontal line. Each change is applied to the same held-out images while the saved model stays fixed.

The noise experiment uses three random noise draws for each noise level. Its shaded region shows the minimum and maximum MAE across those three draws. It describes variation in that small experiment and does not represent statistical confidence in real-world predictions.
