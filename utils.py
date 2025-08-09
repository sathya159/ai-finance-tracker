
import re
import hashlib
from dateutil import parser as dateparser
import pandas as pd
import numpy as np

CURRENCY_RE = re.compile(r"[-+]?\$?\s?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?")

def parse_date_any(s):
    if pd.isna(s):
        return None
    if isinstance(s, (pd.Timestamp,)):
        return pd.to_datetime(s).date()
    try:
        return dateparser.parse(str(s), dayfirst=False, fuzzy=True).date()
    except Exception:
        return None

def to_amount(x):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    s = str(x)
    m = CURRENCY_RE.search(s)
    if not m:
        return None
    amt = m.group(0).replace("$","").replace(",","").strip()
    try:
        return float(amt)
    except Exception:
        return None

def normalize_merchant(s):
    if not s:
        return ""
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # strip common noise tokens
    noise = ["pos", "debit", "credit", "visa", "mc", "auth", "chk", "card", "purchase", "online"]
    parts = [p for p in s.split() if p not in noise]
    return " ".join(parts)

def row_hash(date, desc, amount):
    key = f"{date}|{normalize_merchant(desc)}|{amount:.2f}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()

def end_of_month(dt):
    dt = pd.to_datetime(dt)
    return (dt + pd.offsets.MonthEnd(0)).date()

def start_of_week(dt):
    dt = pd.to_datetime(dt)
    return (dt - pd.offsets.Week(weekday=0)).date()
