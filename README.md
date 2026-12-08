# MedExtract AI

MedExtract AI is a lightweight Streamlit application that reads medical
prescription images and extracts useful prescription details using OCR.

The application is designed to assist with reviewing prescriptions by turning
image-based text into structured information such as:

- Patient name
- Prescription date
- Medicine name
- Dosage
- Frequency
- Duration

The current implementation uses Tesseract OCR for text recognition and a
rule-based parser for identifying common prescription patterns.

## How it works

```text
Upload prescription image
          ↓
Image preprocessing
          ↓
Tesseract OCR
          ↓
Prescription text parsing
          ↓
Structured medicine table and raw OCR text
```

The app performs separate OCR passes for the prescription header and the
medicine section. This helps it identify multiple medicine lines while also
extracting patient and date information.

## Technology stack

- Python 3.11+
- Streamlit — web interface
- Tesseract OCR — text recognition engine
- pytesseract — Python wrapper for Tesseract
- Pillow — image loading and preprocessing
- Regular expressions — rule-based field extraction

## Project structure

```text
MedExtract-AI/
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
└── eval/
    ├── generate_dataset.py
    ├── ground_truth.json
    └── images/
```

## Installation

### 1. Create and activate the virtual environment

From the project directory, run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run the application with the virtual
environment's Python executable directly instead.

### 2. Install Python dependencies

```powershell
python -m pip install -r requirements.txt
```

The dependencies are listed in [requirements.txt](./requirements.txt).

### 3. Install Tesseract OCR

Tesseract is a system application and is installed separately from Python.
On Windows, install Tesseract OCR and confirm that the executable is available
at:

```text
C:\Program Files\Tesseract-OCR\tesseract.exe
```

The current application is configured to use this Windows path directly in
`app.py`. If Tesseract is installed in another location, update
`TESSERACT_PATH` in `app.py`.

## Running the application

Start Streamlit from the project directory:

```powershell
python -m streamlit run app.py
```

Then open the local URL shown in the terminal, usually:

```text
http://localhost:8501
```

## Using the application

1. Open the Streamlit application in a browser.
2. Upload a PNG, JPG, or JPEG prescription image.
3. Review the uploaded image preview.
4. Review the extracted patient name and prescription date.
5. Review the medicine table containing medicine name, dosage, frequency, and
   duration.
6. Use the raw OCR text to compare the extracted values with the source image.

## Evaluation dataset

The repository includes 30 synthetic prescription images under
`eval/images/` and their exact rendered text and metadata in
`eval/ground_truth.json`. The dataset uses fake patient names and invented
medicine-like names only.

To regenerate the dataset deterministically:

```powershell
python eval\generate_dataset.py
```

The generator uses a fixed random seed, includes one to four medicines per
image, uses several Windows fonts including handwriting-style fonts, and marks
10 images as harder examples with tilt, blur, noise, or reduced contrast.

To evaluate the extractor on the dataset:

```powershell
python eval\run_eval.py
```

The evaluator prints precision, recall, F1, OCR character error rate, and
average seconds per image for easy and hard images separately. It compares
original, enhanced, thresholded, and deskewed preprocessing. The enhanced
configuration's prediction comparison is saved to
`eval/predictions.csv`.

## Evaluation results

These are the actual results from running `python eval\run_eval.py` on the
generated dataset on 2026-12-08. The dataset contains 30 images: 20 easy and
10 hard. Scores are shown as decimals from 0 to 1; they are not estimates.

### Preprocessing comparison

| Preprocessing | Group | Macro F1 | OCR CER | Seconds/image |
|---|---:|---:|---:|---:|
| Original | Easy | 0.834 | 0.022 | 1.4612 |
| Original | Hard | 0.751 | 0.036 | 1.6176 |
| Original | All | 0.807 | 0.027 | 1.5133 |
| Enhanced | Easy | 0.894 | 0.007 | 1.5249 |
| Enhanced | Hard | 0.800 | 0.027 | 1.8157 |
| Enhanced | All | 0.862 | 0.014 | 1.6219 |
| Threshold | Easy | 0.875 | 0.007 | 1.4313 |
| Threshold | Hard | 0.845 | 0.018 | 1.4187 |
| Threshold | All | 0.865 | 0.011 | 1.4271 |
| Deskew | Easy | 0.873 | 0.048 | 1.9660 |
| Deskew | Hard | 0.763 | 0.049 | 2.0999 |
| Deskew | All | 0.835 | 0.049 | 2.0106 |

Thresholding produced the highest measured overall Macro F1 in this run
(`0.865`). The CSV still contains the enhanced configuration because enhanced
preprocessing matches the current application flow.

### Field-level results for the enhanced configuration

#### Easy images

| Field | Precision | Recall | F1 |
|---|---:|---:|---:|
| Patient name | 1.000 | 1.000 | 1.000 |
| Prescription date | 1.000 | 1.000 | 1.000 |
| Medicine name | 0.926 | 0.862 | 0.893 |
| Dosage | 1.000 | 0.931 | 0.964 |
| Frequency | 0.585 | 0.534 | 0.559 |
| Duration | 1.000 | 0.897 | 0.945 |

#### Hard images

| Field | Precision | Recall | F1 |
|---|---:|---:|---:|
| Patient name | 0.900 | 0.900 | 0.900 |
| Prescription date | 1.000 | 1.000 | 1.000 |
| Medicine name | 0.852 | 0.719 | 0.780 |
| Dosage | 0.926 | 0.781 | 0.847 |
| Frequency | 0.522 | 0.375 | 0.436 |
| Duration | 1.000 | 0.719 | 0.836 |

### What went wrong

The results show that frequency extraction is the weakest part of the current
system, especially on hard images: its enhanced F1 fell to `0.436`, compared
with `0.559` on easy images. Medicine-name recall also fell from `0.862` to
`0.719` on hard images. This is consistent with OCR misreading handwriting,
blur, noise, contrast changes, or tilted text. Exact-match scoring also counts
a misspelled medicine name as incorrect even when it is visually close.

Deskewing did not help this dataset: its overall CER was `0.049`, compared with
`0.014` for enhanced preprocessing, and its overall Macro F1 was `0.835`.
Thresholding performed better than the current deskew implementation on both
easy and hard images.

### Important evaluation warning

All evaluation images are synthetic and were generated by
`eval/generate_dataset.py`. The patient names are fake, and the medicine names
are invented for evaluation. These images are cleaner and more controlled than
real prescriptions. Real prescriptions will likely score worse because they
can contain more varied handwriting, layouts, lighting, blur, skew, stamps,
folds, background noise, and partially obscured text. The current results must
not be treated as clinical accuracy or evidence that the system is safe for
medical use.

## Current capabilities

- Prescription image upload and preview
- Grayscale conversion, resizing, and contrast enhancement
- Tesseract OCR integration
- Multiple medicine extraction
- Common dosage units such as mg, mcg, g, ml, and percentages
- Common frequency abbreviations such as BID, TID, QD, BD, QID, HS, SOS, and
  PRN
- Basic correction for common OCR substitutions in handwritten prescriptions
- Raw OCR text display for review

## Limitations

This is an early OCR-based prototype. Results depend on image quality,
handwriting clarity, lighting, cropping, and the prescription format.

- Handwritten medicine names may be misspelled by Tesseract.
- Fields may show `Not detected` when the text is unclear or uses an unusual
  format.
- The parser uses rules and does not yet understand every prescription style.
- Extracted information should always be verified against the original
  prescription by a qualified person.
- The application is not a medical diagnosis or treatment system.

## Future improvements

Potential next steps include:

- Better handwriting recognition
- Confidence scores for each extracted field
- Support for more prescription layouts
- Editable extracted fields
- Export to CSV or JSON
- Improved date and medicine-name correction
- Automated tests using representative prescription images

## License

This project is currently intended for learning and prototyping. Add a formal
license before distributing it for production or commercial use.

