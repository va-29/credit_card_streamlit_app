
import re
import io
from datetime import datetime
from typing import List, Dict, Tuple, Optional

import pandas as pd
import streamlit as st
import plotly.express as px

try:
    import pdfplumber
except Exception:
    pdfplumber = None

st.set_page_config(page_title="Credit Card Expense Dashboard", layout="wide", page_icon="💳")

DEFAULT_RULES = [
    {"pattern": "swiggy|zomato|blinkit|instamart|bigbasket|zepto", "category": "Food & Grocery", "subcategory": "Food Delivery / Grocery", "transaction_type": "Expense", "need_type": "Discretionary"},
    {"pattern": "uber|ola|rapido|namma yatri|metro", "category": "Transport", "subcategory": "Cab / Commute", "transaction_type": "Expense", "need_type": "Need"},
    {"pattern": "amazon|flipkart|myntra|ajio|nykaa", "category": "Shopping", "subcategory": "E-commerce", "transaction_type": "Expense", "need_type": "Discretionary"},
    {"pattern": "airtel|jio|vodafone|vi |broadband|wifi", "category": "Utilities", "subcategory": "Mobile / Internet", "transaction_type": "Expense", "need_type": "Need"},
    {"pattern": "netflix|spotify|prime|hotstar|youtube|sony liv|zee5", "category": "Subscriptions", "subcategory": "Entertainment", "transaction_type": "Expense", "need_type": "Discretionary"},
    {"pattern": "fuel|petrol|hpcl|iocl|bpcl|shell", "category": "Transport", "subcategory": "Fuel", "transaction_type": "Expense", "need_type": "Need"},
    {"pattern": "rent|nobroker|housing", "category": "Housing", "subcategory": "Rent", "transaction_type": "Expense", "need_type": "Need"},
    {"pattern": "payment|received|credit card payment|thank you|autopay", "category": "Payment", "subcategory": "Card Payment", "transaction_type": "Payment", "need_type": "Exclude"},
    {"pattern": "refund|reversal|cashback|chargeback", "category": "Refund / Cashback", "subcategory": "Refund", "transaction_type": "Credit", "need_type": "Exclude"},
    {"pattern": "emi|no cost emi", "category": "EMI", "subcategory": "EMI", "transaction_type": "EMI", "need_type": "Need"},
    {"pattern": "forex|mark-up|markup|currency conversion", "category": "Charges", "subcategory": "Forex / Markup", "transaction_type": "Fee", "need_type": "Avoidable"},
    {"pattern": "gst|fee|interest|late payment|overlimit|annual", "category": "Charges", "subcategory": "Fees / Interest", "transaction_type": "Fee", "need_type": "Avoidable"},
    {"pattern": "apollo|pharmacy|pharmeasy|1mg|doctor|hospital|clinic", "category": "Healthcare", "subcategory": "Medical / Pharmacy", "transaction_type": "Expense", "need_type": "Need"},
    {"pattern": "irctc|indigo|vistara|air india|makemytrip|goibibo|booking.com|airbnb", "category": "Travel", "subcategory": "Flights / Travel", "transaction_type": "Expense", "need_type": "Discretionary"},
]

DATE_PATTERNS = [
    r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b",
    r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}\b",
    r"\b[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{2,4}\b",
]
DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%d %b %Y", "%d %B %Y", "%d %b %y", "%d %B %y", "%b %d %Y", "%B %d %Y", "%b %d, %Y", "%B %d, %Y"]

def normalize_date(x):
    if pd.isna(x) or str(x).strip() == "": return pd.NaT
    if isinstance(x, (pd.Timestamp, datetime)): return pd.to_datetime(x).date()
    s = str(x).strip().replace(".", "-")
    for fmt in DATE_FORMATS:
        try: return datetime.strptime(s, fmt).date()
        except Exception: pass
    parsed = pd.to_datetime(s, errors="coerce", dayfirst=True)
    return parsed.date() if pd.notna(parsed) else pd.NaT

def parse_amount(x):
    if pd.isna(x): return None
    s = str(x).replace(",", "").replace("₹", "").replace("INR", "").strip()
    if s == "" or s.lower() in ["nan", "none", "-"]: return None
    s = re.sub(r"\b(dr|cr)\b", "", s, flags=re.I).strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    return float(m.group()) if m else None

def clean_description(s):
    s = "" if pd.isna(s) else str(s)
    return re.sub(r"\s+", " ", s).strip().upper()

def infer_direction(row):
    desc = str(row.get("description", "")).lower()
    raw = " ".join(str(row.get(c, "")) for c in row.index).lower()
    if pd.notna(row.get("debit")) and row.get("debit") not in [None, ""]: return "Debit"
    if pd.notna(row.get("credit")) and row.get("credit") not in [None, ""]: return "Credit"
    if " cr" in raw or "credit" in raw or "refund" in desc or "cashback" in desc or "payment received" in desc: return "Credit"
    return "Debit"

def detect_bank_and_card(file_name: str) -> Tuple[str, str]:
    lower = file_name.lower(); bank = "Other"
    if "axis" in lower: bank = "Axis Bank"
    elif "hdfc" in lower: bank = "HDFC Bank"
    elif "icici" in lower: bank = "ICICI Bank"
    elif "sbi" in lower: bank = "SBI Card"
    elif "amex" in lower or "american" in lower: bank = "AMEX"
    last4 = re.search(r"(?:xx|x{2,}|ending|card)[_\-\s]*(\d{4})", lower)
    card = f"{bank} Credit Card" + (f" XX{last4.group(1)}" if last4 else "")
    return bank, card

def detect_statement_month(file_name: str, df: pd.DataFrame) -> str:
    if "txn_date" in df and df["txn_date"].notna().any():
        d = pd.to_datetime(df["txn_date"], errors="coerce").dropna()
        if len(d): return d.dt.strftime("%Y-%m").mode().iloc[0]
    name = file_name.lower(); months = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}; y = re.search(r"20\d{2}", name)
    for mon, num in months.items():
        if mon in name and y: return f"{int(y.group()):04d}-{num:02d}"
    return datetime.today().strftime("%Y-%m")

def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy(); df.columns = [str(c).strip().lower().replace("\n", " ") for c in df.columns]
    rename = {}
    for c in df.columns:
        cc = c.lower()
        if any(k in cc for k in ["transaction date", "txn date", "date"]): rename[c] = "txn_date"
        elif any(k in cc for k in ["posting date", "post date"]): rename[c] = "post_date"
        elif any(k in cc for k in ["description", "details", "merchant", "particular"]): rename[c] = "description"
        elif any(k in cc for k in ["debit", "spent", "purchase"]): rename[c] = "debit"
        elif any(k in cc for k in ["credit", "payment", "refund"]): rename[c] = "credit"
        elif cc in ["amount", "amount (inr)", "inr"] or "amount" in cc: rename[c] = "amount"
    return df.rename(columns=rename)

def extract_from_pdf(file, password: Optional[str] = None) -> pd.DataFrame:
    if pdfplumber is None: raise RuntimeError("pdfplumber is not installed. Run: pip install -r requirements.txt")
    rows = []; file_bytes = file.getvalue()
    with pdfplumber.open(io.BytesIO(file_bytes), password=password or "") as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            for table in page.extract_tables() or []:
                if table and len(table) >= 2 and table[0]:
                    temp = pd.DataFrame(table[1:], columns=[str(h).strip() if h else f"col_{i}" for i, h in enumerate(table[0])])
                    temp["_page"] = page_no; rows.append(temp)
            text = page.extract_text() or ""
            for line in text.split("\n"):
                if not any(re.search(p, line) for p in DATE_PATTERNS): continue
                amounts = re.findall(r"(?:INR|₹)?\s*-?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?\s*(?:Dr|Cr|DR|CR)?", line)
                if not amounts: continue
                dm = None
                for p in DATE_PATTERNS:
                    dm = re.search(p, line)
                    if dm: break
                if not dm: continue
                date_txt = dm.group(); amt_txt = amounts[-1]
                rows.append(pd.DataFrame([{"txn_date": date_txt, "description": line.replace(date_txt, "").replace(amt_txt, ""), "amount": amt_txt, "_page": page_no}]))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()

def extract_from_excel_or_csv(file) -> pd.DataFrame:
    return pd.read_csv(file) if file.name.lower().endswith(".csv") else pd.read_excel(file)

def transform_raw(raw: pd.DataFrame, source_file: str) -> pd.DataFrame:
    if raw.empty: return pd.DataFrame()
    df = standardize_columns(raw)
    if "description" not in df.columns:
        text_cols = [c for c in df.columns if df[c].astype(str).str.len().mean() > 8]
        if text_cols: df = df.rename(columns={text_cols[0]: "description"})
    if "txn_date" not in df.columns:
        for c in df.columns:
            parsed = df[c].apply(normalize_date)
            if parsed.notna().sum() >= max(1, len(df) * 0.2): df["txn_date"] = df[c]; break
    for col in ["txn_date", "post_date", "description", "debit", "credit", "amount"]:
        if col not in df.columns: df[col] = None
    df["txn_date"] = df["txn_date"].apply(normalize_date)
    df["post_date"] = df["post_date"].apply(normalize_date)
    df["description"] = df["description"].apply(clean_description)
    df["debit"] = df["debit"].apply(parse_amount)
    df["credit"] = df["credit"].apply(parse_amount)
    df["amount"] = df.apply(lambda r: r["debit"] if pd.notna(r["debit"]) else (r["credit"] if pd.notna(r["credit"]) else parse_amount(r.get("amount"))), axis=1)
    df["direction"] = df.apply(infer_direction, axis=1)
    df = df[(df["description"].astype(str).str.len() > 2) & df["amount"].notna() & df["txn_date"].notna()]
    bank, card = detect_bank_and_card(source_file)
    df["source_file"] = source_file; df["bank"] = bank; df["card_name"] = card; df["statement_month"] = detect_statement_month(source_file, df)
    return df[["statement_month", "card_name", "bank", "txn_date", "post_date", "description", "debit", "credit", "amount", "direction", "source_file"]].copy()

def apply_rules(df: pd.DataFrame, rules: List[Dict]) -> pd.DataFrame:
    df = df.copy(); df["category"]="Uncategorized"; df["subcategory"]="Uncategorized"; df["transaction_type"]="Review"; df["need_type"]="Review"; df["include_in_spend"]="Yes"; df["review_flag"]="Needs Review"
    for idx, row in df.iterrows():
        desc = str(row.get("description", "")); matched = False
        for rule in rules:
            try:
                if re.search(str(rule.get("pattern", "")), desc, flags=re.I):
                    for col, key in [("category","category"),("subcategory","subcategory"),("transaction_type","transaction_type"),("need_type","need_type")]: df.at[idx, col] = rule.get(key, df.at[idx, col])
                    matched = True; break
            except re.error: continue
        if matched:
            ttype = df.at[idx, "transaction_type"]
            df.at[idx, "include_in_spend"] = "No" if ttype in ["Payment", "Credit", "Refund"] or row.get("direction") == "Credit" else "Yes"
            df.at[idx, "review_flag"] = ""
        elif row.get("direction") == "Credit": df.at[idx, "include_in_spend"] = "No"
    df["txn_date"] = pd.to_datetime(df["txn_date"], errors="coerce")
    df["month_key"] = df["txn_date"].dt.strftime("%Y-%m"); df["year"] = df["txn_date"].dt.year; df["week"] = df["txn_date"].dt.isocalendar().week.astype("Int64")
    df["txn_id"] = df["card_name"].astype(str)+"|"+df["txn_date"].dt.strftime("%Y%m%d")+"|"+df["description"].astype(str).str[:25]+"|"+df["amount"].round(2).astype(str)
    return df

def money(x):
    try: return f"₹{x:,.0f}"
    except Exception: return "₹0"

st.title("💳 Credit Card Statement Analyzer")
st.caption("Upload monthly statements → automatic PDF/CSV extraction → categorization → dashboard. Designed to run locally.")
with st.sidebar:
    st.header("1) Upload statements")
    files = st.file_uploader("Upload PDF / CSV / Excel statements", type=["pdf", "csv", "xlsx", "xls"], accept_multiple_files=True)
    password = st.text_input("PDF password, if required", type="password")
    st.header("2) Category rules")
    rules_df = st.data_editor(pd.DataFrame(DEFAULT_RULES), num_rows="dynamic", use_container_width=True)
    rules = rules_df.to_dict("records")
    st.download_button("Download rules CSV", rules_df.to_csv(index=False).encode("utf-8"), "category_rules.csv", "text/csv")

if not files:
    st.info("Upload one or more statements to begin. CSV/XLSX is most reliable; PDF works best for selectable-text statements."); st.stop()
all_parts, errors = [], []
for f in files:
    try:
        raw = extract_from_pdf(f, password) if f.name.lower().endswith(".pdf") else extract_from_excel_or_csv(f)
        part = transform_raw(raw, f.name)
        if not part.empty: all_parts.append(part)
        else: errors.append(f"{f.name}: no transaction rows detected")
    except Exception as e: errors.append(f"{f.name}: {e}")
if errors:
    with st.expander("Extraction warnings / errors", expanded=True):
        for e in errors: st.warning(e)
if not all_parts:
    st.error("No usable transactions were extracted. Try CSV/XLSX exports or check whether the PDF is scanned/encrypted."); st.stop()

df = apply_rules(pd.concat(all_parts, ignore_index=True).drop_duplicates(), rules)
spend_df = df[(df["include_in_spend"]=="Yes") & (df["direction"]=="Debit")].copy()
st.sidebar.header("3) Dashboard filters")
months = sorted(df["month_key"].dropna().unique().tolist()); cards = sorted(df["card_name"].dropna().unique().tolist())
selected_months = st.sidebar.multiselect("Month", months, default=months); selected_cards = st.sidebar.multiselect("Card", cards, default=cards)
filtered = df[df["month_key"].isin(selected_months) & df["card_name"].isin(selected_cards)].copy()
filtered_spend = filtered[(filtered["include_in_spend"]=="Yes") & (filtered["direction"]=="Debit")].copy()

c1,c2,c3,c4,c5 = st.columns(5)
total = filtered_spend["amount"].sum(); cnt=len(filtered_spend); avg=filtered_spend["amount"].mean() if cnt else 0; largest=filtered_spend["amount"].max() if cnt else 0; uncat=len(filtered[filtered["review_flag"]=="Needs Review"])
c1.metric("Total spend", money(total)); c2.metric("Transactions", f"{cnt:,}"); c3.metric("Avg txn", money(avg)); c4.metric("Largest txn", money(largest)); c5.metric("Needs review", f"{uncat:,}")

left,right = st.columns(2)
with left:
    st.subheader("Spend by category"); cat = filtered_spend.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    st.plotly_chart(px.bar(cat, x="category", y="amount", text_auto=".2s"), use_container_width=True)
with right:
    st.subheader("Need vs discretionary"); nd = filtered_spend.groupby("need_type", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    st.plotly_chart(px.pie(nd, names="need_type", values="amount", hole=0.45), use_container_width=True)
left,right = st.columns(2)
with left:
    st.subheader("Spend by card"); card = filtered_spend.groupby("card_name", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    st.plotly_chart(px.bar(card, x="card_name", y="amount", text_auto=".2s"), use_container_width=True)
with right:
    st.subheader("Monthly trend"); trend = spend_df.groupby("month_key", as_index=False)["amount"].sum().sort_values("month_key")
    st.plotly_chart(px.line(trend, x="month_key", y="amount", markers=True), use_container_width=True)

st.subheader("Top merchants / descriptions")
top = filtered_spend.groupby("description", as_index=False).agg(spend=("amount","sum"), txn_count=("amount","count")).sort_values("spend", ascending=False).head(25)
st.dataframe(top, use_container_width=True)
st.subheader("Transaction ledger")
cols = ["txn_date","statement_month","card_name","bank","description","amount","direction","category","subcategory","transaction_type","need_type","review_flag","source_file"]
st.dataframe(filtered[cols].sort_values("txn_date", ascending=False), use_container_width=True, height=420)
st.subheader("Exceptions / needs review")
st.dataframe(filtered[filtered["review_flag"]=="Needs Review"][cols], use_container_width=True, height=240)

buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="openpyxl") as writer:
    filtered.to_excel(writer, sheet_name="Txn_Master", index=False); pd.DataFrame(rules).to_excel(writer, sheet_name="Category_Rules", index=False); cat.to_excel(writer, sheet_name="Spend_By_Category", index=False); top.to_excel(writer, sheet_name="Top_Merchants", index=False)
st.download_button("⬇️ Download analyzed Excel", data=buf.getvalue(), file_name="credit_card_analysis.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
st.download_button("⬇️ Download transaction CSV", data=filtered.to_csv(index=False).encode("utf-8"), file_name="credit_card_transactions.csv", mime="text/csv")
