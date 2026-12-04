"""Retrain the VitalCare model from insurance.csv.

Usage:  python train.py
The bundled insurance.csv is only a 4-row sample, which is far too small to give a
trustworthy model. Replace it with the full 1,338-row 'Medical Cost Personal Datasets'
insurance.csv (columns: age,sex,bmi,children,smoker,region,charges) and run this script.
"""
import sys
from pathlib import Path

import json

import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split

HERE = Path(__file__).resolve().parent
df = pd.read_csv(HERE / "insurance.csv")
if len(df) < 200:
    sys.exit(f"insurance.csv has only {len(df)} rows. Add the full dataset first.")

X = pd.get_dummies(df.drop(columns="charges"), columns=["sex", "smoker", "region"], drop_first=True)
cols = ["age", "bmi", "children", "sex_male", "smoker_yes",
        "region_northwest", "region_southeast", "region_southwest"]
X = X.reindex(columns=cols, fill_value=0).astype(float)
Xtr, Xte, ytr, yte = train_test_split(X, df["charges"], test_size=0.2, random_state=2)
m = LinearRegression().fit(Xtr, ytr)
print("R2 train:", round(r2_score(ytr, m.predict(Xtr)), 3), "| R2 test:", round(r2_score(yte, m.predict(Xte)), 3))
print(dict(zip(cols, m.coef_.round(1))))
m = LinearRegression().fit(X, df["charges"])
json.dump({"features": cols, "coef": [float(c) for c in m.coef_], "intercept": float(m.intercept_)},
          open(HERE / "insurance_model.json", "w"), indent=1)
print("Saved insurance_model.json")
