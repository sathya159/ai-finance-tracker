
import io, re, os
import pandas as pd
import pdfplumber
from PIL import Image
import pytesseract
import cv2
from .utils import parse_date_any, to_amount, normalize_merchant

CSV_CANDIDATES = [
    # common bank CSV headings (we will try to auto-detect)
    ["date","description","amount"],
    ["date","memo","amount"],
    ["posted date","description","amount"],
    ["transaction date","description","amount"],
    ["date","details","amount"],
]

def read_csv(file_bytes):
    df = pd.read_csv(io.BytesIO(file_bytes))
    # Try standardize
    lower_cols = [c.lower().strip() for c in df.columns]
    df.columns = lower_cols

    # Find columns
    date_col = None
    desc_col = None
    amt_col = None

    for cand in CSV_CANDIDATES:
        try:
            dc = cand[0]
            xc = cand[1]
            ac = cand[2]
            if dc in lower_cols and ac in lower_cols:
                date_col = dc
                amt_col = ac
                desc_col = xc if xc in lower_cols else None
                break
        except Exception:
            pass

    if not date_col:
        # heuristic fallback
        for c in lower_cols:
            if "date" in c:
                date_col = c
                break
    if not amt_col:
        for c in lower_cols:
            if "amount" in c or "amt" in c or "debit" in c:
                amt_col = c
                break
    if not desc_col:
        for c in lower_cols:
            if "description" in c or "memo" in c or "details" in c or "payee" in c:
                desc_col = c
                break

    records = []
    for _, row in df.iterrows():
        date = parse_date_any(row.get(date_col))
        amount = to_amount(row.get(amt_col))
        desc = str(row.get(desc_col)) if desc_col else ""
        if date and amount is not None:
            is_income = amount > 0 and ("credit" in (desc.lower() if desc else "") or amount > 0)
            # treat debits as expenses (negative amounts often in CSVs) -> normalize to positive
            if amount < 0:
                amount = -amount
                is_income = False
            records.append({"date": date, "description": desc or "", "amount": float(amount), "is_income": is_income})
    return pd.DataFrame(records)

def read_pdf(file_bytes, tesseract_cmd=None):
    # first try text extraction via pdfplumber tables/lines
    records = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        text_lines = []
        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                text_lines.append(line)

    recs = parse_lines_for_transactions(text_lines)
    records.extend(recs)

    # If nothing found, fallback to OCR each page image
    if not records:
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                im = page.to_image(resolution=200).original
                text = pytesseract.image_to_string(im)
                records.extend(parse_lines_for_transactions(text.splitlines()))
    return pd.DataFrame(records)

def read_image(file_bytes, tesseract_cmd=None):
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    image = Image.open(io.BytesIO(file_bytes))
    # optional: preprocess to improve OCR
    cv = cv2.cvtColor(cv2.imdecode(
        np.frombuffer(file_bytes, dtype=np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2GRAY)
    cv = cv2.threshold(cv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    text = pytesseract.image_to_string(cv)
    return pd.DataFrame(parse_lines_for_transactions(text.splitlines()))

AMOUNT_RE = re.compile(r"[-+]?\$?\s?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?")
DATE_HINT = re.compile(r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{4}[-/]\d{1,2}[-/]\d{1,2})\b")

def parse_lines_for_transactions(lines):
    from .utils import parse_date_any, to_amount, normalize_merchant
    records = []
    buf = []
    for line in lines:
        s = str(line).strip()
        if not s:
            continue
        # heuristic: if a line contains both a date hint and an amount, treat as a record boundary
        has_amt = AMOUNT_RE.search(s) is not None
        has_date = DATE_HINT.search(s) is not None
        buf.append(s)
        if has_amt and has_date:
            joined = " | ".join(buf)
            amount = to_amount(joined)
            date = parse_date_any(joined)
            desc = joined
            if amount is not None and date is not None:
                records.append({
                    "date": date,
                    "description": desc,
                    "amount": abs(float(amount)),
                    "is_income": (amount > 0 and "credit" in desc.lower())
                })
            buf = []
    # flush last buffer heuristic
    if buf:
        joined = " | ".join(buf)
        amount = to_amount(joined)
        date = parse_date_any(joined)
        if amount is not None and date is not None:
            records.append({
                "date": date,
                "description": joined,
                "amount": abs(float(amount)),
                "is_income": (amount > 0 and "credit" in joined.lower())
            })
    return records
