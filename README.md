# AI Finance Tracker (Free, Local-First)

A Streamlit web app that lets you upload **bank statements (CSV/PDF)** or **screenshots**,
auto-extracts transactions (OCR for images/PDF), **auto-categorizes**, asks you when unsure,
and tracks **weekly/monthly spend**, **income vs. overspend**, and **where to save**.  
Data is stored locally in **SQLite** by default.

## Features
- Upload CSV, PDF, or images (JPG/PNG) of statements
- OCR via Tesseract (install the Tesseract engine on your OS)
- Auto-categorization using rules + a small ML model trained from your feedback
- "Ask me when unsure" workflow
- Custom categories & budgets
- Income & pay frequency to compute overspending
- Weekly & monthly breakdowns, top categories/merchants
- Recurring payment (subscription) detection
- Export to CSV

## 100% Free Stack
- Streamlit, Pandas, scikit-learn, SQLite (SQLAlchemy), pdfplumber, pytesseract

## Local Setup
1) **Install Python 3.10+**
2) (Recommended) Create a virtual environment
3) Install dependencies:
```
pip install -r requirements.txt
```
4) **Install Tesseract OCR engine** (needed for screenshots / some PDFs):
   - Windows: Download installer from the official Tesseract project page.
   - Mac: `brew install tesseract`
   - Linux (Ubuntu): `sudo apt-get install tesseract-ocr`
   Then, if `tesseract` is not on PATH, set its path in the app sidebar (Advanced Settings).

5) Run the app:
```
streamlit run app.py
```

## Deploy Free (Optional)
- **Streamlit Community Cloud**: push this folder to a GitHub repo, then deploy.
  (If OCR is required, the hosting environment also needs Tesseract available.)

## Notes
- OCR from screenshots can vary by bank format; the app will ask you to confirm uncertain rows.
- You can always fix categories and the ML will learn from your feedback.
- Your data stays in `finance.db` (SQLite) by default.

## Files
- `app.py` — main Streamlit app
- `db.py` — database models & helpers (SQLite)
- `parsers.py` — CSV/PDF/Image parsing + OCR
- `categorizer.py` — rules + ML model
- `utils.py` — helpers (date parsing, hashing, normalization)
- `requirements.txt` — pip dependencies
- `README.md` — this file
