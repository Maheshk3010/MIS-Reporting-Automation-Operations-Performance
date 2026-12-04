"""Single place for reporting-period and business-rule settings."""

import pandas as pd

PERIOD_START = pd.Timestamp("2026-07-01")
PERIOD_END = pd.Timestamp("2026-09-30")            # last day of the reporting period
PERIOD_END_TS = PERIOD_END + pd.Timedelta(hours=23, minutes=59, seconds=59)
BRANCHES = ["Pune", "Mumbai", "Nashik", "Nagpur", "Aurangabad"]
AMOUNT_TOLERANCE_INR = 1.00                        # reconciliation tolerance agreed with finance
PLANNED_AOV_INR = 2700                             # average order value used when targets were set
LATE_BUCKETS_HRS = [0, 6, 12, 24, 48, float("inf")]
LATE_BUCKET_LABELS = ["0-6 h", "6-12 h", "12-24 h", "24-48 h", "48 h+"]

# Who fixes each exception, and how (used in the exception list)
EXCEPTION_ACTIONS = {
    "missing_branch": ("Operations data entry", "Update the branch in the source system"),
    "invalid_status": ("Operations data entry", "Correct the status to an allowed value"),
    "non_positive_order_value": ("Operations / Finance", "Confirm the order value; correct it at source"),
    "delivered_before_dispatched": ("Logistics team", "Fix the dispatch or delivery timestamp"),
    "delivered_without_delivery_time": ("Logistics team", "Add the proof-of-delivery timestamp"),
    "cancelled_but_dispatched": ("Operations", "Check whether the shipment was recalled"),
    "order_date_outside_period": ("MIS team", "Check the export date filter"),
}
