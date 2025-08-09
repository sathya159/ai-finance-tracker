
import streamlit as st
import pandas as pd
import numpy as np
from datetime import date, timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db import init_db, SessionLocal, Transaction, Rule, Category, Income
from utils import row_hash, normalize_merchant, end_of_month, start_of_week
from parsers import read_csv, read_pdf, read_image
from categorizer import SmartCategorizer, DEFAULT_CATEGORIES

session = init_db()
db = SessionLocal()

st.set_page_config(page_title="AI Finance Tracker", layout="wide")

st.title("💸 AI Finance Tracker (Free)")

with st.sidebar:
    st.header("Upload")
    tesseract_path = st.text_input("Advanced: Tesseract path (optional)", value="", help="Set if Tesseract is not on PATH")
    file = st.file_uploader("Upload CSV, PDF, or image", type=["csv","pdf","png","jpg","jpeg"])
    if st.button("Process Upload", type="primary") and file:
        try:
            if file.type == "text/csv" or file.name.lower().endswith(".csv"):
                df = read_csv(file.read())
                source = "csv"
            elif file.type == "application/pdf" or file.name.lower().endswith(".pdf"):
                df = read_pdf(file.read(), tesseract_cmd=tesseract_path or None)
                source = "pdf"
            else:
                df = read_image(file.read(), tesseract_cmd=tesseract_path or None)
                source = "ocr"
            st.session_state["last_df"] = df
            st.session_state["last_source"] = source
            st.success(f"Parsed {len(df)} rows from {file.name}")
        except Exception as e:
            st.error(f"Failed to parse: {e}")

    st.header("Income & Pay")
    with st.form("income_form"):
        amount = st.number_input("Net Pay Amount", min_value=0.0, step=100.0, value=0.0)
        freq = st.selectbox("Pay Frequency", ["weekly","biweekly","semimonthly","monthly"])
        next_dt = st.date_input("Next Pay Date", value=date.today())
        save_income = st.form_submit_button("Save Income")
    if save_income:
        q = db.query(Income).first()
        if q is None:
            q = Income(amount=amount, pay_frequency=freq, next_pay_date=next_dt)
            db.add(q)
        else:
            q.amount = amount; q.pay_frequency = freq; q.next_pay_date = next_dt
        db.commit()
        st.success("Income settings saved.")

    st.header("Categories")
    with st.form("cat_form"):
        new_cat = st.text_input("Add Category")
        budget = st.number_input("Monthly Budget (optional)", min_value=0.0, step=50.0, value=0.0)
        add_cat = st.form_submit_button("Add/Update")
    if add_cat and new_cat.strip():
        name = new_cat.strip()
        cat = db.query(Category).filter(Category.name==name).first()
        if cat is None:
            db.add(Category(name=name, monthly_budget=budget))
        else:
            cat.monthly_budget = budget
        db.commit()
        st.success(f"Category '{name}' saved.")

    st.header("Rules")
    with st.form("rule_form"):
        pat = st.text_input("If merchant/description contains...", placeholder="e.g., starbucks")
        rcat = st.text_input("Then set category to...", placeholder="e.g., Dining")
        add_rule = st.form_submit_button("Add Rule")
    if add_rule and pat and rcat:
        db.add(Rule(pattern=pat.strip(), category=rcat.strip()))
        db.commit()
        st.success("Rule added.")

# Import last parsed df
if "last_df" in st.session_state:
    df_new = st.session_state["last_df"].copy()
    source = st.session_state.get("last_source","manual")
    if not df_new.empty:
        st.subheader("Review & Import")
        st.dataframe(df_new.head(50), use_container_width=True)
        if st.button("Import to database"):
            rows_added = 0
            for _, r in df_new.iterrows():
                sha = row_hash(r["date"], r["description"], r["amount"])
                tx = Transaction(
                    date=r["date"], description=r["description"], merchant=normalize_merchant(r["description"]),
                    amount=float(r["amount"]), is_income=bool(r.get("is_income", False)), category="Uncategorized",
                    source=source, sha=sha
                )
                try:
                    db.add(tx); db.commit(); rows_added += 1
                except IntegrityError:
                    db.rollback()
            st.success(f"Imported {rows_added} new rows.")
else:
    st.info("Upload a statement to get started, or scroll down to view your dashboard.")

st.divider()

# ---------- Categorization & Reviewing ----------
st.header("Categorize & Confirm")
# build rules and labeled data
rules_df = pd.DataFrame([{"pattern": r.pattern, "category": r.category} for r in db.query(Rule).all()])
labeled_df = pd.DataFrame([
    {"description": t.description, "category": t.category} for t in db.query(Transaction).filter(Transaction.category!="Uncategorized").all()
])
catzr = SmartCategorizer(rules_df=rules_df, labeled_df=labeled_df if len(labeled_df)>0 else None)

uncat = pd.DataFrame([
    {"id": t.id, "date": t.date, "description": t.description, "amount": t.amount, "is_income": t.is_income}
    for t in db.query(Transaction).filter(Transaction.category=="Uncategorized").order_by(Transaction.date.desc()).limit(200).all()
])

if uncat.empty:
    st.success("No uncategorized transactions. Nice!")
else:
    # apply rules first
    suggested = []
    confs = []
    for _, row in uncat.iterrows():
        rcat = catzr.apply_rules(row["description"])
        if rcat:
            suggested.append(rcat); confs.append(0.99)
        else:
            p, c = catzr.predict([row["description"]])
            suggested.append(p[0]); confs.append(c[0])
    uncat["suggested_category"] = suggested
    uncat["confidence"] = confs

    # ask for low-confidence items (<0.75)
    needs_review = uncat[uncat["confidence"] < 0.75].copy()
    st.write(f"Found {len(needs_review)} items needing your input (low confidence).")
    if not needs_review.empty:
        for i, row in needs_review.iterrows():
            with st.expander(f"{row['date']} • ${row['amount']:.2f} • {row['description'][:80]}..."):
                new_cat = st.text_input(f"Category for TX #{row['id']}", value=row["suggested_category"], key=f"cat_{row['id']}")
                if st.button(f"Save TX #{row['id']}", key=f"save_{row['id']}"):
                    tx = db.query(Transaction).get(int(row["id"]))
                    if tx:
                        tx.category = new_cat.strip() or "Uncategorized"
                        tx.user_feedback = True
                        db.commit()
                        st.success("Saved.")

    # bulk accept remaining suggestions
    if st.button("Auto-apply high-confidence suggestions"):
        apply_df = uncat[uncat["confidence"] >= 0.75]
        count = 0
        for _, row in apply_df.iterrows():
            tx = db.query(Transaction).get(int(row["id"]))
            if tx:
                tx.category = row["suggested_category"]
                db.commit(); count += 1
        st.success(f"Applied {count} categories.")

st.divider()

# ---------- Dashboard ----------
st.header("Dashboard")

txs = pd.DataFrame([
    {"date": t.date, "description": t.description, "merchant": t.merchant, "amount": t.amount,
     "is_income": t.is_income, "category": t.category}
    for t in db.query(Transaction).order_by(Transaction.date.desc()).all()
])

if txs.empty:
    st.info("No data yet. Import some transactions to see your dashboard.")
else:
    txs["date"] = pd.to_datetime(txs["date"])
    this_month = pd.Timestamp.today().to_period("M").to_timestamp()
    month_df = txs[(txs["date"] >= this_month) & (~txs["is_income"])].copy()

    st.subheader("This Month Overview")
    col1, col2, col3, col4 = st.columns(4)
    total_spend = float(month_df["amount"].sum()) if not month_df.empty else 0.0
    income_row = db.query(Income).first()
    # estimate monthly income based on frequency
    monthly_income = 0.0
    if income_row and income_row.amount and income_row.pay_frequency:
        if income_row.pay_frequency == "weekly":
            monthly_income = income_row.amount * 52 / 12
        elif income_row.pay_frequency == "biweekly":
            monthly_income = income_row.amount * 26 / 12
        elif income_row.pay_frequency == "semimonthly":
            monthly_income = income_row.amount * 24 / 12
        else:
            monthly_income = income_row.amount
    overspend = total_spend - monthly_income if monthly_income>0 else total_spend

    col1.metric("Total Spend (Month)", f"${total_spend:,.2f}")
    col2.metric("Est. Monthly Income", f"${monthly_income:,.2f}")
    col3.metric("Overspend vs Income", f"${overspend:,.2f}")
    num_tx = len(month_df)
    col4.metric("# Transactions", f"{num_tx}")

    st.subheader("Spending by Category (Month)")
    cat_grp = month_df.groupby("category")["amount"].sum().sort_values(ascending=False)
    st.bar_chart(cat_grp)

    st.subheader("Weekly Trend (last 8 weeks)")
    recent = txs[(~txs["is_income"]) & (txs["date"] >= (pd.Timestamp.today() - pd.Timedelta(days=56)))]
    week = recent.set_index("date").resample("W")["amount"].sum()
    st.line_chart(week)

    st.subheader("Top Merchants (Month)")
    merch = month_df.groupby("merchant")["amount"].sum().sort_values(ascending=False).head(10)
    st.bar_chart(merch)

    st.subheader("Subscriptions / Recurring")
    # detect merchants with ~30d periodicity (simple heuristic)
    subs = []
    for m, g in txs[~txs["is_income"]].groupby("merchant"):
        g = g.sort_values("date")
        if len(g) >= 3:
            deltas = g["date"].diff().dropna().dt.days.values
            if np.all((deltas >= 26) & (deltas <= 35)):
                subs.append({"merchant": m, "count": len(g), "avg_amount": float(g["amount"].mean())})
    subs_df = pd.DataFrame(subs).sort_values("avg_amount", ascending=False)
    if subs_df.empty:
        st.info("No clear recurring payments found.")
    else:
        st.dataframe(subs_df, use_container_width=True)

    st.subheader("Savings Suggestions")
    tips = []
    # categories exceeding simple 50/30/20 rule-of-thumb for wants
    wants = ["Dining","Entertainment","Shopping","Travel","Subscriptions"]
    wants_spend = month_df[month_df["category"].isin(wants)]["amount"].sum()
    if monthly_income > 0:
        target_wants = 0.30 * monthly_income
        if wants_spend > target_wants:
            tips.append(f"Discretionary spend is ${wants_spend:,.2f} vs target ${target_wants:,.2f}. Try a 10% reduction in Dining/Shopping.")

    # biggest category reduction potential
    if not cat_grp.empty:
        top_cat = cat_grp.index[0]
        cut10 = 0.10 * cat_grp.iloc[0]
        tips.append(f"Cut 10% from '{top_cat}' to save ~${cut10:,.2f} this month.")

    # subscriptions suggestion
    if not subs_df.empty:
        s0 = subs_df.iloc[0]
        tips.append(f"Review '{s0['merchant']}' subscription (~${s0['avg_amount']:.2f}/charge).")

    if tips:
        for t in tips:
            st.write("• " + t)
    else:
        st.write("You're on track! No obvious cuts needed.")

st.divider()

# ---------- Export ----------
st.header("Export & Backup")
colA, colB = st.columns(2)
with colA:
    if st.button("Export Transactions CSV"):
        txs = pd.DataFrame([
            {"date": t.date, "description": t.description, "merchant": t.merchant, "amount": t.amount,
             "is_income": t.is_income, "category": t.category}
            for t in db.query(Transaction).order_by(Transaction.date).all()
        ])
        st.download_button("Download CSV", data=txs.to_csv(index=False), file_name="transactions_export.csv", mime="text/csv")

with colB:
    if st.button("Backup Database (finance.db)"):
        with open("finance.db","rb") as f:
            st.download_button("Download finance.db", data=f.read(), file_name="finance.db", mime="application/octet-stream")
