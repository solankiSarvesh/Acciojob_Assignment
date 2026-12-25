"""Comprehensive raw data audit for Zippto Night Owl v1.1."""
import os
import json
import pandas as pd
import numpy as np

RAW = r"D:\acciojob_assignment\data\raw"

orders = pd.read_csv(os.path.join(RAW, "orders.csv"), dtype={"order_id": str, "promo_code": str})
customers = pd.read_csv(os.path.join(RAW, "customers.csv"))
stores = pd.read_csv(os.path.join(RAW, "stores.csv"))
riders = pd.read_csv(os.path.join(RAW, "riders.csv"))
exp = pd.read_csv(os.path.join(RAW, "experiment_assignment.csv"))

with open(os.path.join(RAW, "cost_sheet.json")) as f:
    cost_sheet = json.load(f)
rider_costs = pd.read_csv(os.path.join(RAW, "cost_rider_by_hour.csv"))

print("=== SHAPES ===")
for name, df in [("orders", orders), ("customers", customers), ("stores", stores), ("riders", riders), ("experiment", exp)]:
    print(f"{name}: {df.shape}")

print("\n=== ORDERS DTYPES & NULLS ===")
print(orders.isnull().sum())

print("\n=== STATUS VALUES ===")
print(orders["status"].value_counts(dropna=False))

print("\n=== SOURCE_SYSTEM VALUES ===")
print(orders["source_system"].value_counts(dropna=False))

print("\n=== IS_TEST VALUES ===")
print(orders["is_test"].value_counts(dropna=False))

print("\n=== CITY RAW VALUES ===")
print(orders["city"].value_counts(dropna=False).to_dict())

print("\n=== PROMO_CODE VALUES ===")
print(orders["promo_code"].value_counts(dropna=False))

print("\n=== TIMESTAMP FORMATS ===")
is_z = orders["created_at"].str.endswith("Z", na=False)
is_t = orders["created_at"].str.contains("T", na=False)
is_offset = orders["created_at"].str.contains(r"\+", na=False)
print(f"ends with Z: {is_z.sum()}, contains T: {is_t.sum()}, contains +: {is_offset.sum()}")
print("Cross-tab source_system vs ends_with_Z:")
print(pd.crosstab(orders["source_system"].fillna("NULL"), is_z))
print("Sample Z timestamps:", orders.loc[is_z, "created_at"].head(5).tolist())
print("Sample non-Z timestamps:", orders.loc[~is_z, "created_at"].head(5).tolist())
print("Sample non-Z containing T:", orders.loc[~is_z & is_t, "created_at"].head(5).tolist())
print("Sample Z with source_system!=legacy_pos:", orders.loc[is_z & (orders["source_system"] != "legacy_pos"), ["order_id","source_system","created_at","status"]].head(5))

print("\n=== ORDER_ID PATTERNS ===")
is_refund_id = orders["order_id"].str.endswith("-R", na=False)
print(f"order_id ending in -R: {is_refund_id.sum()}")
print("Cross-tab status vs ends_with_-R:")
print(pd.crosstab(orders["status"].fillna("NULL"), is_refund_id))

print("\n=== DUPLICATES ===")
print("Exact full-row duplicates:", orders.duplicated().sum())
print("Duplicate order_id (keep='first'):", orders.duplicated(subset=["order_id"]).sum())
print("Total rows involved in dup order_id:", orders.duplicated(subset=["order_id"], keep=False).sum())
dup_ids = orders[orders.duplicated(subset=["order_id"], keep=False)]
print("Dup order_ids by status:\n", dup_ids["status"].value_counts(dropna=False))
print("Dup order_ids by source_system:\n", dup_ids["source_system"].value_counts(dropna=False))
print("Dup order_ids by is_test:\n", dup_ids["is_test"].value_counts(dropna=False))
print("Sample dup rows that are NOT exact full-row dupes:")
not_exact = dup_ids[~orders.loc[dup_ids.index].duplicated(keep=False)]
print(f"Count of order_id dupes where rows differ: {len(not_exact)}")
if len(not_exact) > 0:
    print(not_exact.sort_values("order_id").head(10).to_string())

print("\n=== NEGATIVE VALUES & OUTLIERS ===")
for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
    print(f"{col}: min={orders[col].min()}, max={orders[col].max()}, neg={(orders[col] < 0).sum()}, zero={(orders[col] == 0).sum()}, null={orders[col].isna().sum()}")
print("Non-REFUNDED rows with gmv <= 0:", len(orders[(orders["status"] != "REFUNDED") & (orders["gmv"] <= 0)]))
print("REFUNDED rows with gmv >= 0:", len(orders[(orders["status"] == "REFUNDED") & (orders["gmv"] >= 0)]))
print("REFUNDED rows with is_test==True:", len(orders[(orders["status"] == "REFUNDED") & (orders["is_test"] == True)]))

print("\n=== TEST ORDERS ===")
test_rows = orders[orders["is_test"] == True]
print("is_test==True count:", len(test_rows))
print("test rows by status:\n", test_rows["status"].value_counts(dropna=False))
print("test rows customer_id samples:", test_rows["customer_id"].value_counts().head(10))
print("Any customer_id not in customers.csv?")
missing_cust = orders[~orders["customer_id"].isin(customers["customer_id"])]
print("Orders with customer_id not in customers.csv:", len(missing_cust))
if len(missing_cust) > 0:
    print(missing_cust["customer_id"].value_counts().head(10))
    print(missing_cust["is_test"].value_counts(dropna=False))
    print(missing_cust["status"].value_counts(dropna=False))
print("Orders with store_id not in stores.csv:", (~orders["store_id"].isin(stores["store_id"])).sum())
print("Orders with rider_id not in riders.csv:", (~orders["rider_id"].isin(riders["rider_id"])).sum())

print("\n=== DIMENSIONS CHECK ===")
print("Customers null:", customers.isnull().sum().to_dict(), "dup id:", customers["customer_id"].duplicated().sum())
print("Customers cities:", customers["city"].value_counts().to_dict())
print("Customers signup min/max:", customers["signup_date"].min(), customers["signup_date"].max())
print("Experiment null:", exp.isnull().sum().to_dict(), "dup id:", exp["customer_id"].duplicated().sum())
print("Experiment groups:", exp["experiment_group"].value_counts(dropna=False).to_dict())
print("Experiment assigned_at:", exp["assigned_at"].value_counts(dropna=False).to_dict())
print("Stores night_enabled by city:\n", pd.crosstab(stores["city"], stores["night_enabled"]))
print("Riders by city:\n", riders["city"].value_counts().to_dict())

print("\n=== REFUND LINKAGE CHECK ===")
refs = orders[orders["status"] == "REFUNDED"].copy()
refs["base_order_id"] = refs["order_id"].str.replace(r"-R$", "", regex=True)
delivered_ids = set(orders[orders["status"] == "DELIVERED"]["order_id"])
all_nonref_ids = set(orders[orders["status"] != "REFUNDED"]["order_id"])
print("Total refund rows (raw):", len(refs))
print("Unique refund order_ids:", refs["order_id"].nunique())
print("Unique base_order_ids:", refs["base_order_id"].nunique())
print("Refund base_order_id in DELIVERED:", refs["base_order_id"].isin(delivered_ids).sum())
print("Refund base_order_id in non-REFUNDED:", refs["base_order_id"].isin(all_nonref_ids).sum())
base_status = orders[orders["status"] != "REFUNDED"].drop_duplicates("order_id").set_index("order_id")["status"]
print("Base order statuses for refunds:\n", refs["base_order_id"].map(base_status).value_counts(dropna=False))
print("Refund rows vs base order GMV (first 5):")
base_gmv = orders[orders["status"] != "REFUNDED"].drop_duplicates("order_id").set_index("order_id")["gmv"]
refs["base_gmv"] = refs["base_order_id"].map(base_gmv)
refs["ratio"] = refs["gmv"] / refs["base_gmv"]
print(refs["ratio"].describe())
print("Are all refunds full (-1.0) or partial?", (np.isclose(refs["ratio"], -1.0, atol=0.01)).value_counts().to_dict())

print("\n=== CHECK ORDER CITY VS STORE CITY ===")
store_city = stores.set_index("store_id")["city"]
clean_city = orders["city"].str.strip().str.lower().map({
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "bengalooru": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai", "mum": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram", "ggn": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
})
print("Unmapped raw cities:", orders.loc[clean_city.isna(), "city"].value_counts(dropna=False).to_dict())
mismatch = (clean_city != orders["store_id"].map(store_city))
print("Order city != Store city (after mapping):", mismatch.sum())
if mismatch.sum() > 0:
    print(orders.loc[mismatch, ["order_id","city","store_id","customer_id","is_test"]].head(10))

print("\n=== CHECK DELIVERY TIME / PROMISED MINUTES / DISCOUNT / FEE ===")
deliv = orders[orders["status"] == "DELIVERED"]
print("Delivered with null delivered_minutes:", deliv["delivered_minutes"].isna().sum())
print("Delivered promised_minutes dist:\n", deliv["promised_minutes"].value_counts(dropna=False))
print("Delivered delivered_minutes quantiles:", deliv["delivered_minutes"].quantile([0,0.01,0.05,0.5,0.95,0.99,1]).to_dict())
print("Non-delivered with non-null delivered_minutes:", orders[orders["status"] != "DELIVERED"]["delivered_minutes"].notna().sum())
print("Delivery fee value counts (DELIVERED):\n", deliv["delivery_fee"].value_counts(dropna=False).head(20))
print("Discount > GMV:", (deliv["discount"] > deliv["gmv"]).sum())
print("Discount > 0 without promo_code:", ((deliv["discount"] > 0) & deliv["promo_code"].isna()).sum())
print("Discount == 0 with promo_code:", ((deliv["discount"] == 0) & deliv["promo_code"].notna()).sum())
print("Promo codes vs discount ratio:\n", deliv[deliv["promo_code"].notna()].groupby("promo_code").apply(lambda g: (g["discount"]/g["gmv"]).describe(), include_groups=False))

print("\n=== DATE RANGE CHECK ===")
ts_utc = pd.to_datetime(orders["created_at"], format="ISO8601", utc=True)
print("Min/max UTC-parsed:", ts_utc.min(), ts_utc.max())
# Check properly: Z rows are UTC -> convert to IST; non-Z rows are IST naive -> localize to IST
is_z_mask = orders["created_at"].str.endswith("Z", na=False)
dt_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns, Asia/Kolkata]")
dt_ist.loc[is_z_mask] = pd.to_datetime(orders.loc[is_z_mask, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata")
dt_ist.loc[~is_z_mask] = pd.to_datetime(orders.loc[~is_z_mask, "created_at"]).dt.tz_localize("Asia/Kolkata")
print("Min/max IST:", dt_ist.min(), dt_ist.max())
print("Hour distribution (IST) all raw:\n", dt_ist.dt.hour.value_counts().sort_index().to_dict())
print("Night orders (00-04 IST) before vs after launch (2026-09-28):")
launch = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
is_night = dt_ist.dt.hour.isin([0,1,2,3])
print("Pre-launch night rows:", ((dt_ist < launch) & is_night).sum())
print("Post-launch night rows:", ((dt_ist >= launch) & is_night).sum())
print("Pre-launch night non-test delivered:", ((dt_ist < launch) & is_night & (orders["status"]=="DELIVERED") & (~orders["is_test"])).sum())
print("Post-launch night non-test delivered:", ((dt_ist >= launch) & is_night & (orders["status"]=="DELIVERED") & (~orders["is_test"])).sum())
