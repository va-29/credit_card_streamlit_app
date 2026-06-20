# Credit Card Statement Analyzer — Streamlit App

Upload monthly credit-card statements and get an automatic expense dashboard.

## Features
- Upload multiple PDF / CSV / Excel statements
- Extract transaction tables from PDFs using pdfplumber
- Normalize dates, amounts, debit/credit direction, bank and card name
- Auto-categorize merchants using editable keyword rules
- Dashboard: KPIs, category mix, card-wise spend, need vs discretionary, top merchants, monthly trend
- Download analyzed Excel and CSV outputs

## Run locally
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Mac/Linux activation:
```bash
source .venv/bin/activate
```

## Security
Run locally. Do not store CVV, OTP, PIN, full card number, or net-banking passwords. Use masked card names only.

## PDF limitations
PDF extraction works best for selectable-text and table-based PDFs. If a statement is scanned/image-only, use your bank's CSV/XLSX export or add OCR support.
