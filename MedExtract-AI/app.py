"""MedExtract AI - initial Streamlit application."""

import re

from PIL import Image, ImageOps
import pytesseract
import streamlit as st


TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

DOSAGE_PATTERN = (
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|kg|ml|l|%)"
    r"(?:\s*/\s*\w+)?\b"
)

MEDICINE_FREQUENCY_PATTERN = (
    r"\b(?:once|twice|thrice|one|two|three)\s+times?\s+(?:a|per)\s+day\b|"
    r"\b(?:once|twice|thrice|one|two|three)\s+times?\s+daily\b|"
    r"\b(?:once|twice|thrice|one|two|three)\s+daily\b|"
    r"\b(?:at\s+|in\s+the\s+)(?:morning|afternoon|evening|night)\b|"
    r"\b(?:every\s+\d+\s+hours?|\d+\s+times?\s+(?:a|per)\s+day|"
    r"daily|morning|afternoon|evening|night|BID|OD|BD|TID|TDS|QID|QD|HS|SOS|PRN)\b"
)

OCR_CONFIG = "--psm 6"
HEADER_OCR_CONFIG = "--psm 4"
MEDICINE_OCR_CONFIG = "--psm 4"


def prepare_image_for_ocr(image: Image.Image) -> Image.Image:
    """Improve contrast and resolution before sending an image to Tesseract."""
    grayscale_image = image.convert("L")
    enlarged_image = grayscale_image.resize(
        (grayscale_image.width * 2, grayscale_image.height * 2)
    )
    return ImageOps.autocontrast(enlarged_image)


def normalize_ocr_text(ocr_text: str) -> str:
    """Correct a few common OCR substitutions in prescription abbreviations."""
    corrections = (
        (r"\bms\b", "mg"),
        (r"\bma\b", "mg"),
        (r"\bF(?=\s*[-]?\s*(?:days?|weeks?|months?)\b)", "7"),
        (r"\bSO\b", "50"),
        (r"\bIOO\b", "100"),
        (r"\bti\b", "10"),
        (r"\bmy\b", "mg"),
        (r"\bSID\b", "BID"),
        (r"\b6D\b", "BD"),
        (r"\bTIV\b", "TID"),
        (r"\bQV\b", "QD"),
        (r"\bZip\b", "BID"),
        (r"\bti\s+mg\b", "10 mg"),
    )
    normalized_text = ocr_text
    for pattern, replacement in corrections:
        normalized_text = re.sub(
            pattern, replacement, normalized_text, flags=re.IGNORECASE
        )
    return normalized_text


def extract_details(ocr_text: str) -> dict[str, str]:
    """Extract common prescription fields from raw OCR text."""
    details = {
        "patient_name": "Not detected",
        "medicine_name": "Not detected",
        "medicines": [],
        "dosage": "Not detected",
        "frequency": "Not detected",
        "duration": "Not detected",
        "prescription_date": "Not detected",
    }

    lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]
    text = "\n".join(lines)

    patient_match = re.search(
        r"(?:patient\s*name|patient|name)\s*[:\-]?\s*([A-Za-z][A-Za-z .'-]{1,}?)(?=\s+(?:age|address|date)\b|$)",
        text,
        re.IGNORECASE | re.MULTILINE,
    )
    if patient_match:
        details["patient_name"] = patient_match.group(1).strip()
    else:
        for line in lines:
            header_match = re.search(
                r"\b(?:patient\s*name|patient|name)\b\s*[:\-]?\s*(.+)",
                line,
                re.IGNORECASE,
            )
            if not header_match:
                continue
            candidate_name = re.split(
                r"\b(?:age|address|date)\b",
                header_match.group(1),
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip(" :,-")
            if candidate_name:
                details["patient_name"] = candidate_name
                break

    date_pattern = (
        r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
        r"\d{4}[/-]\d{1,2}[/-]\d{1,2}|"
        r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b"
    )
    date_match = re.search(
        rf"(?:prescription\s*)?date\s*[:\-]?\s*({date_pattern})",
        text,
        re.IGNORECASE,
    ) or re.search(date_pattern, text, re.IGNORECASE)
    if date_match:
        details["prescription_date"] = (
            date_match.group(1) if date_match.lastindex else date_match.group(0)
        )
    else:
        date_header = re.search(
            r"\b(?:prescription\s*)?date\b\s*[:\-]?\s*([^\n]+)",
            text,
            re.IGNORECASE,
        )
        if date_header:
            date_candidate = date_header.group(1)
            date_candidate = date_candidate.translate(
                str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "Z": "2"})
            )
            tolerant_date = re.search(
                r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{1,4}\b", date_candidate
            )
            if tolerant_date:
                details["prescription_date"] = tolerant_date.group(0)

    medicine_match = re.search(
        r"(?:medicine|medication|drug)\s*(?:name)?\s*[:\-]\s*([^\n,]+)",
        text,
        re.IGNORECASE,
    )
    if medicine_match:
        details["medicine_name"] = medicine_match.group(1).strip()

    dosage_match = re.search(DOSAGE_PATTERN, text, re.IGNORECASE)
    if dosage_match:
        details["dosage"] = dosage_match.group(0).strip()

    frequency_match = re.search(
        MEDICINE_FREQUENCY_PATTERN,
        text,
        re.IGNORECASE,
    )
    if frequency_match:
        details["frequency"] = frequency_match.group(0).strip()

    duration_match = re.search(
        r"\b(?:for\s+)?\d+\s*(?:days?|weeks?|months?)\b",
        text,
        re.IGNORECASE,
    )
    if duration_match:
        details["duration"] = re.sub(
            r"^for\s+", "", duration_match.group(0).strip(), flags=re.IGNORECASE
        )

    medicines = extract_medicines(lines)
    details["medicines"] = medicines
    if medicines:
        details["medicine_name"] = ", ".join(
            medicine["Medicine name"] for medicine in medicines
        )

    if details["medicine_name"] == "Not detected" and dosage_match:
        dosage_line = next(
            (line for line in lines if dosage_match.group(0).lower() in line.lower()),
            "",
        )
        medicine_prefix = dosage_line[: dosage_line.lower().find(dosage_match.group(0).lower())]
        medicine_prefix = re.sub(r"^\s*\d+[.)-]?\s*", "", medicine_prefix)
        medicine_prefix = medicine_prefix.strip(" -:,.")
        if medicine_prefix:
            details["medicine_name"] = medicine_prefix

    return details


def extract_medicines(lines: list[str]) -> list[dict[str, str]]:
    """Extract one medicine record from each dosage-containing OCR line."""
    medicines = []
    seen_medicines = set()

    for line in lines:
        dosage_match = re.search(DOSAGE_PATTERN, line, re.IGNORECASE)
        if not dosage_match:
            continue

        medicine_name = line[: dosage_match.start()]
        medicine_name = re.sub(r"^\s*\d+[.)-]?\s*", "", medicine_name)
        medicine_name = medicine_name.strip(" -:,. ")
        if not medicine_name:
            continue

        frequency_match = re.search(
            MEDICINE_FREQUENCY_PATTERN, line, re.IGNORECASE
        )
        duration_match = re.search(
            r"\b(?:for\s+)?\d+\s*(?:days?|weeks?|months?)\b",
            line,
            re.IGNORECASE,
        )
        dosage = dosage_match.group(0).strip()
        medicine_key = (medicine_name.casefold(), dosage.casefold())
        if medicine_key in seen_medicines:
            continue
        seen_medicines.add(medicine_key)
        medicines.append(
            {
                "Medicine name": medicine_name,
                "Dosage": dosage,
                "Frequency": frequency_match.group(0).strip()
                if frequency_match
                else "Not detected",
                "Duration": re.sub(
                    r"^for\s+", "", duration_match.group(0).strip(), flags=re.IGNORECASE
                )
                if duration_match
                else "Not detected",
            }
        )

    return medicines


st.set_page_config(
    page_title="MedExtract AI",
    page_icon="💊",
    layout="centered",
)

st.title("MedExtract AI")
st.write("Upload a prescription image to begin extracting medication details.")

uploaded_file = st.file_uploader(
    "Choose a prescription image",
    type=["png", "jpg", "jpeg"],
)

if uploaded_file is not None:
    image = Image.open(uploaded_file)
    st.image(image, caption="Uploaded prescription", use_container_width=True)

    try:
        ocr_image = prepare_image_for_ocr(image)
        extracted_text = pytesseract.image_to_string(ocr_image, config=OCR_CONFIG)

        header_source = image.crop(
            (0, 0, image.width, int(image.height * 0.30))
        )
        header_text = pytesseract.image_to_string(
            prepare_image_for_ocr(header_source), config=HEADER_OCR_CONFIG
        )

        medicine_source = image.crop(
            (
                int(image.width * 0.08),
                int(image.height * 0.28),
                int(image.width * 0.95),
                int(image.height * 0.92),
            )
        )
        medicine_region = prepare_image_for_ocr(medicine_source)
        medicine_text = pytesseract.image_to_string(
            medicine_region, config=MEDICINE_OCR_CONFIG
        )
        parsed_text = normalize_ocr_text(f"{extracted_text}\n{header_text}")
        parsed_medicine_text = normalize_ocr_text(medicine_text)
    except pytesseract.TesseractNotFoundError:
        st.error(f"Tesseract OCR was not found at: {TESSERACT_PATH}")
    else:
        details = extract_details(parsed_text)
        medicine_records = extract_medicines(parsed_medicine_text.splitlines())
        if medicine_records:
            details["medicines"] = medicine_records

        st.subheader("Prescription details")
        first_column, second_column = st.columns(2)
        with first_column:
            st.text_input("Patient name", details["patient_name"], disabled=True)
        with second_column:
            st.text_input("Prescription date", details["prescription_date"], disabled=True)

        if details["medicines"]:
            st.subheader("Medicines")
            st.dataframe(details["medicines"], hide_index=True, use_container_width=True)
        else:
            st.info("No medicine lines were detected.")

        st.subheader("Extracted text")
        st.text_area("Raw OCR output", extracted_text, height=250)
else:
    st.caption("Supported formats: PNG, JPG, and JPEG")
