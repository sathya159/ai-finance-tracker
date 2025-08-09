
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
import numpy as np
from rapidfuzz import fuzz
from .utils import normalize_merchant

DEFAULT_CATEGORIES = [
    "Rent","Utilities","Groceries","Dining","Transport","Fuel","Shopping",
    "Entertainment","Health","Insurance","Travel","Subscriptions","Fees",
    "Income","Savings","Transfers","Uncategorized"
]

class SmartCategorizer:
    def __init__(self, rules_df=None, labeled_df=None):
        self.rules_df = rules_df if rules_df is not None else pd.DataFrame(columns=["pattern","category"])
        self.model = None
        if labeled_df is not None and not labeled_df.empty:
            self.train(labeled_df)

    def apply_rules(self, text):
        t = normalize_merchant(text)
        # exact and fuzzy matching
        for _, r in self.rules_df.iterrows():
            pat = r["pattern"]
            if not isinstance(pat, str): 
                continue
            if pat.lower() in t:
                return r["category"]
            if fuzz.partial_ratio(pat.lower(), t) >= 90:
                return r["category"]
        return None

    def train(self, labeled_df):
        df = labeled_df.copy()
        df["text"] = df["description"].fillna("").map(normalize_merchant)
        df = df[df["category"].notna() & (df["category"] != "Uncategorized")]
        if len(df) < 10:
            self.model = None
            return
        X = df["text"]
        y = df["category"]
        self.model = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1,2), min_df=1)),
            ("lr", LogisticRegression(max_iter=1000))
        ])
        self.model.fit(X, y)

    def predict(self, texts):
        # returns (pred, confidence)
        preds = ["Uncategorized"] * len(texts)
        confs = [0.0] * len(texts)
        if self.model is None:
            return preds, confs
        X = [normalize_merchant(t) for t in texts]
        probs = None
        try:
            probs = self.model.predict_proba(X)
            classes = list(self.model.classes_)
            for i, x in enumerate(X):
                idx = int(np.argmax(probs[i]))
                preds[i] = classes[idx]
                confs[i] = float(np.max(probs[i]))
        except Exception:
            # fall back to decision function if no probas
            raw = self.model.decision_function(X)
            classes = list(self.model.classes_)
            for i in range(len(X)):
                row = raw[i]
                idx = int(np.argmax(row))
                preds[i] = classes[idx]
                confs[i] = float(row[idx] / (np.sum(np.abs(row)) + 1e-9))
        return preds, confs
