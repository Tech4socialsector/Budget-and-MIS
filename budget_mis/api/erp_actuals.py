import io
import xml.etree.ElementTree as ET
from collections import defaultdict

import frappe
import requests

from budget_mis.api.adjustments import get_adjustments_month_wise, get_monthly_adjustments
from budget_mis.utils import guest_api, get_allowed_units, require_system_manager_on_direct_call
from budget_mis.api.response_crypto import is_direct_http_call
from budget_mis.api.helper import (
    get_peoplesoft_prod_credentials,
    format_financial_year,
    get_actuals_cache_duration_seconds,
    cache_with_single_flight,
)
from budget_mis.master.doctype.erp_actuals_call_log.erp_actuals_call_log import log_call

ACTUALS_CACHE_TTL = 15 * 60


#========================================= ERP Actuals API Month wise =======================================================================
# Raw PeopleSoft pull for one fiscal_year/accounting_period, merged with Frappe-side adjustment rows for the same period - cached server-side (shared across all users), since this is a real, slow (up to 120s) external PeopleSoft HTTP call. Cache lifetime is ERP Credentials.actuals_cache_duration_minutes (read fresh each call, so changing it takes effect immediately, no restart needed): once that interval passes, the NEXT call for this exact (fiscal_year, accounting_period) re-fetches from the ERP and overwrites the stale entry with the fresh response - every other (fiscal_year, accounting_period) combination has its own separate cache key/expiry and is completely unaffected by this one expiring or refreshing.
#
# Logs every call (ERP Actuals Call Log) as a cache Hit or a real Miss
# (fetched) - the cache-presence check here is read-only, purely to decide
# which outcome to log; cache_with_single_flight below still does its own
# real get/set/lock dance exactly as before, so this adds zero behavior
# change to the actual caching/single-flight guarantee, only observability.
@guest_api
def get_actuals_from_erp_month_wise(fiscal_year: str | int | None, accounting_period: str | int | None):
    # Raw, unscoped PeopleSoft rows (and a live ERP call on a cache miss):
    # System Manager only when called directly over HTTP.
    require_system_manager_on_direct_call(get_actuals_from_erp_month_wise)
    cache_key = f"budget_mis:erp_actuals_month_wise:{fiscal_year}:{accounting_period}"
    was_cached = frappe.cache().get_value(cache_key) is not None

    start = frappe.utils.now_datetime()
    result = cache_with_single_flight(
        cache_key,
        fetch_fn=lambda: _get_actuals_from_erp_month_wise_raw(fiscal_year, accounting_period),
        is_cacheable=lambda result: result.get("status") == "success",
        expires_in_sec=get_actuals_cache_duration_seconds(),
    )
    duration_ms = int((frappe.utils.now_datetime() - start).total_seconds() * 1000)

    log_call(
        call_type="Fetch",
        fiscal_year=fiscal_year,
        accounting_period=accounting_period,
        cache_result="Hit" if was_cached else "Miss (fetched)",
        status="Success" if result.get("status") == "success" else "Failed",
        duration_ms=duration_ms,
        source="get_actuals_from_erp_month_wise",
        error_message=result.get("error") if result.get("status") != "success" else None,
    )

    return result


def _get_actuals_from_erp_month_wise_raw(fiscal_year, accounting_period):

    try:
        username, password = get_peoplesoft_prod_credentials()

        if not username or not password:
            frappe.throw("ERP credentials are not configured")

        base_url = (
            "https://pserp.azimpremjifoundation.org:8053/"
            "PSIGW/RESTListeningConnector/"
            "PSFT_EP/ExecuteQuery.v1/PUBLIC/"
            "Z_MIS_ACTUALS_BY_PERIOD/XMLP/NONFILE"
        )

        api_url = (
            f"{base_url}"
            f"?isconnectedquery=N"
            f"&maxrows=100000"
            f"&prompt_uniquepromptname=FISCAL_YEAR,ACCOUNTING_PERIOD"
            f"&prompt_fieldvalue={fiscal_year},{accounting_period}"
        )

        erp_rows = []  # ← initialize once, here

        response = requests.get(
            api_url,
            headers={"Accept": "application/xml"},
            auth=(username, password),
            timeout=90
        )

        if response.status_code != 200:
            frappe.log_error("ERP HTTP Error", response.text[:500])
        else:
            try:
                root = ET.fromstring(response.content)
            except ET.ParseError:
                frappe.log_error("XML Parse Error", response.text[:500])
            else:
                for row_elem in root.iter():
                    if row_elem.tag.lower().endswith("row"):
                        row_data = {
                            child.tag.split("}")[-1].lower(): child.text
                            for child in row_elem
                        }
                        erp_rows.append(row_data)

        frappe_rows = get_adjustments_month_wise(format_financial_year(fiscal_year), accounting_period)

        combined_rows = erp_rows + frappe_rows

        return {
            "status": "success",
            "fiscal_year": fiscal_year,
            "accounting_period": accounting_period,
            "count": len(combined_rows),
            "data": combined_rows
        }

    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        frappe.log_error("ERP Timeout", "Request timed out")
        return {
            "status": "failed",
            "error": "The ERP system did not respond in time. Please try again in a few minutes."
        }

    except Exception:
        frappe.log_error("API Error", frappe.get_traceback())
        return {
            "status": "failed",
            "error": "Unexpected server error"
        }


#========================================= ERP Trial Balance API =======================================================================
# Real PeopleSoft trial balance pull for one fiscal_year/accounting_period -
# same shape as _get_actuals_from_erp_month_wise_raw above (same base URL
# host/path convention, same isconnectedquery/maxrows/prompt_* query
# params, same generic <Row> child-tag-name-lowercased parsing), just a
# different query name (Z_MIS_TB_BY_PERIOD instead of Z_MIS_ACTUALS_BY_PERIOD)
# and a different response shape once parsed - no "Adjustments" merge here
# (adjustments are a Monthly MIS/actuals-only concept, not something a
# trial balance pull needs). Caching/single-flight/call-logging is the
# caller's own job (budget_mis.api.trial_balance.get_trial_balance_from_erp),
# same division of responsibility as get_actuals_from_erp_month_wise vs
# this function's own sibling above.
#
# Confirmed against a real live response: this query returns only
# business_unit/account/deptid/operating_unit/posted_total_amt - the exact
# same 5 fields this file's own actuals pull gets, with NO separate GL
# account-description field at all (account is purely the GL code number,
# e.g. "40100", nothing else). budget_mis's own GL-code-adjacent doctypes
# (GL Code, GL code Mapping) don't carry a description either, so "account"
# here is left unset (None) rather than faked from the GL code itself -
# trial_balance.py's own _build_unit_drilldown_tree GL-line label
# (f"{gl_code} - {account}".strip(" -")) already collapses cleanly to just
# the bare GL code when account is falsy, instead of a misleading
# "40100 - 40100".
def fetch_trial_balance_from_erp_raw(fiscal_year, accounting_period):
    try:
        username, password = get_peoplesoft_prod_credentials()

        if not username or not password:
            frappe.throw("ERP credentials are not configured")

        base_url = (
            "https://pserp.azimpremjifoundation.org:8053/"
            "PSIGW/RESTListeningConnector/"
            "PSFT_EP/ExecuteQuery.v1/PUBLIC/"
            "Z_MIS_TB_BY_PERIOD/XMLP/NONFILE"
        )

        api_url = (
            f"{base_url}"
            f"?isconnectedquery=N"
            f"&maxrows=100000"
            f"&prompt_uniquepromptname=FISCAL_YEAR,ACCOUNTING_PERIOD"
            f"&prompt_fieldvalue={fiscal_year},{accounting_period}"
        )

        raw_rows = []

        response = requests.get(
            api_url,
            headers={"Accept": "application/xml"},
            auth=(username, password),
            timeout=90,
        )

        if response.status_code != 200:
            frappe.log_error("ERP HTTP Error (Trial Balance)", response.text[:500])
        else:
            try:
                root = ET.fromstring(response.content)
            except ET.ParseError:
                frappe.log_error("XML Parse Error (Trial Balance)", response.text[:500])
            else:
                for row_elem in root.iter():
                    if row_elem.tag.lower().endswith("row"):
                        row_data = {
                            child.tag.split("}")[-1].lower(): child.text
                            for child in row_elem
                        }
                        raw_rows.append(row_data)

        rows = []
        for r in raw_rows:
            rows.append({
                "business_unit": r.get("business_unit"),
                "gl_code": r.get("account"),
                "account": None,
                "amount": float(r.get("posted_total_amt") or 0),
                # Cost Center/Location Code ERP codes (deptid/operating_unit
                # in PeopleSoft's own raw field names) - carried through so
                # trial_balance.py's own drill-down can group by cost
                # center+location within a unit, the same way every other
                # actuals row elsewhere in this app already does.
                "deptid": r.get("deptid"),
                "operating_unit": r.get("operating_unit"),
            })

        return {
            "status": "success",
            "fiscal_year": fiscal_year,
            "accounting_period": accounting_period,
            "count": len(rows),
            "data": rows,
            # The untouched PeopleSoft dicts (pre-remapping) - kept
            # alongside `data` rather than only exposing the remapped
            # shape, so a caller that needs to inspect the real field
            # names/values PeopleSoft actually sent (e.g.
            # get_trial_balance_raw_from_erp below) can do so from this
            # same cached fetch, without triggering a second live ERP
            # call just to see the raw response.
            "raw_rows": raw_rows,
        }

    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        frappe.log_error("ERP Timeout (Trial Balance)", "Request timed out")
        return {
            "status": "failed",
            "error": "The ERP system did not respond in time. Please try again in a few minutes.",
        }

    except Exception:
        frappe.log_error("API Error (Trial Balance)", frappe.get_traceback())
        return {
            "status": "failed",
            "error": "Unexpected server error",
        }


# fetch_actuals_month_wise/fetch_actuals_ytd take no unit param at all and
# are cached+shared across every caller - correct for internal callers
# (which must keep seeing everything and filter it themselves afterward),
# but these are also directly reachable from the live Vue "ERP Actuals"
# page (ErpActuals.vue), so a direct HTTP call previously returned the
# ENTIRE organization's raw ERP actuals to any logged-in user regardless of
# their own Finance user access. Filtering the already-computed/cached
# result on the way OUT (never mutating the cached object itself) closes
# this without touching the shared-cache-then-filter behavior internal
# callers depend on.
def _scope_rows_to_allowed_units(rows, fn):
    if not is_direct_http_call(fn):
        return rows
    allowed_units = get_allowed_units()
    if allowed_units is None:
        return rows
    if not allowed_units:
        return []
    return [r for r in rows if str(r.get("business_unit")) in allowed_units]


# * ==============================================================  PeopleSoft API - Testing server  =====================================================================================
# Legacy/unused-in-anger sibling of fetch_actuals_ytd below: same month-wise-then-filter-to-YTD shape but does NOT merge in Monthly Adjustment rows (no get_monthly_adjustments call) - kept only for whatever still points at the old "Testing server" PeopleSoft path.
@guest_api
def fetch_actuals_ytd_legacy(fiscal_year: str | int | None, accounting_period: str | int | None):
    try:
        fiscal_year = int(fiscal_year)
        accounting_period = int(accounting_period)
    except (TypeError, ValueError):
        frappe.throw("fiscal_year and accounting_period must be integers")

    month_wise = fetch_actuals_month_wise(fiscal_year, accounting_period)
    if month_wise.get("status") != "success":
        return month_wise

    rows = [r for r in month_wise.get("data", []) if str(r.get("accounting_period")) != "0"]
    rows = _scope_rows_to_allowed_units(rows, fetch_actuals_ytd_legacy)

    return {
        "status": "success",
        "params": {
            "fiscal_year": fiscal_year,
            "accounting_period": accounting_period
        },
        "data": rows
    }


# * ==============================================================  PeopleSoft API - Prod, accounting period without opening balance  =====================================================================================
# Raw (ungrouped) YTD actuals: takes fetch_actuals_month_wise's raw ERP rows, drops the opening-balance row (accounting_period == "0"), and merges in Monthly Adjustment rows via get_monthly_adjustments (the CUMULATIVE-to-date adjustments helper, not get_adjustments_month_wise's per-period version) - this is the production path find_unmapped_combinations and others call; fetch_actuals_ytd_legacy above is its Testing-server-only sibling without the adjustments merge.
@guest_api
def fetch_actuals_ytd(fiscal_year: str | int | None, accounting_period: str | int | None):
    try:
        month_wise = fetch_actuals_month_wise(fiscal_year, accounting_period)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        return {
            "status": "failed",
            "error": "The ERP system did not respond in time. Please try again in a few minutes."
        }
    except Exception:
        frappe.log_error(
            title="PeopleSoft API Error",
            message=frappe.get_traceback()
        )
        return {
            "status": "failed",
            "error": "Unexpected server error"
        }

    if month_wise.get("status") != "success":
        return month_wise

    erp_rows = [r for r in month_wise.get("data", []) if str(r.get("accounting_period")) != "0"]
    frappe_rows = get_monthly_adjustments(format_financial_year(fiscal_year), accounting_period)
    combined_rows = _scope_rows_to_allowed_units(erp_rows + frappe_rows, fetch_actuals_ytd)

    return {
        "status": "success",
        "fiscal_year": fiscal_year,
        "accounting_period": accounting_period,
        "count": len(combined_rows),
        "data": combined_rows
    }


# * ==============================================================  PeopleSoft API - Prod, month-wise  =====================================================================================
# Thin wrapper around get_actuals_from_erp_month_wise (the one real,
# cached, single-flight-protected HTTP fetch above) that additionally
# scopes the result to the calling user's allowed units on a genuine
# direct HTTP call - internal callers (group_actuals_by_dimension etc.)
# keep seeing the full, unscoped result and filter it themselves later.
@guest_api
def fetch_actuals_month_wise(fiscal_year: str | int | None, accounting_period: str | int | None):
    result = get_actuals_from_erp_month_wise(fiscal_year, accounting_period)
    if is_direct_http_call(fetch_actuals_month_wise):
        return {**result, "data": _scope_rows_to_allowed_units(result.get("data", []), fetch_actuals_month_wise)}
    return result


# * ==============================================================  PeopleSoft API - grouped by business dimensions  =====================================================================================
# erp_actuals' OWN group_actuals_by_dimension - distinct from grouped_actuals.py's function of the same name. This one collapses raw ERP month-wise rows to (business_unit, account/GL-code, deptid, operating_unit, accounting_period), summing posted_total_amt - no Expenses/GL code Mapping join yet (that join happens one level up, in group_actuals_month_wise below, which is what grouped_actuals.py's same-named function is actually built on top of).
@guest_api
def group_actuals_by_dimension(fiscal_year: str | int | None, accounting_period: str | int | None):
    try:
        month_wise = fetch_actuals_month_wise(fiscal_year, accounting_period)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        frappe.log_error("PeopleSoft Timeout", "ERP request timed out")
        return {"status": "failed", "error": "The ERP system did not respond in time. Please try again in a few minutes."}
    except Exception:
        frappe.log_error("PeopleSoft API Unexpected Error", frappe.get_traceback())
        return {"status": "failed", "error": "Unexpected server error"}

    if month_wise.get("status") != "success":
        return month_wise

    grouped = {}
    for row_data in month_wise.get("data", []):
        if str(row_data.get("accounting_period")) == "0":
            continue

        key = (
            row_data.get("business_unit"),
            row_data.get("account"),
            row_data.get("deptid"),
            row_data.get("operating_unit"),
            row_data.get("accounting_period")
        )

        amt = float(row_data.get("posted_total_amt") or 0)

        if key not in grouped:
            grouped[key] = {
                "business_unit": key[0],
                "account": key[1],
                "deptid": key[2],
                "operating_unit": key[3],
                "accounting_period": key[4],
                "posted_total_amt": amt
            }
        else:
            grouped[key]["posted_total_amt"] += amt

    result = _scope_rows_to_allowed_units(list(grouped.values()), group_actuals_by_dimension)

    return {
        "status": "success",
        "fiscal_year": fiscal_year,
        "accounting_period": accounting_period,
        "count": len(result),
        "data": result
    }


# * ==============================================================  PeopleSoft API - GL-code level breakdown  =====================================================================================
# erp_actuals' OWN group_actuals_by_gl_code - distinct from grouped_actuals.py's function of the same name. Built on top of group_actuals_month_wise (already GL-mapped/Expenses-joined, period-wise) and re-collapses by (unit, deptid, operating_unit, head/sub_head/type_of_expense, sequence_id, GL account), dropping the period dimension.
@guest_api
def group_actuals_by_gl_code(fiscal_year: str | int | None, accounting_period: str | int | None):
    month_wise = group_actuals_month_wise(fiscal_year, accounting_period)

    if month_wise.get("status") != "success":
        return {"status": month_wise.get("status", "failed"), "fiscal_year": fiscal_year, "data": []}

    month_wise_data = _scope_rows_to_allowed_units(month_wise.get("data", []), group_actuals_by_gl_code)

    grouped = defaultdict(float)

    for record in month_wise_data:
        key = (
            record.get("business_unit"),
            record.get("deptid"),
            record.get("operating_unit"),
            record.get("head_of_expense"),
            record.get("sub_head_of_expense"),
            record.get("type_of_expense"),
            record.get("sequence_id"),
            record.get("account"),
        )
        grouped[key] += float(record.get("total_posted_amt") or 0)

    final_output = []
    for (
        business_unit,
        deptid,
        operating_unit,
        head_of_expense,
        sub_head_of_expense,
        type_of_expense,
        sequence_id,
        account,
    ), total_sum in grouped.items():
        final_output.append({
            "sequence_id": sequence_id,
            "business_unit": business_unit,
            "deptid": deptid,
            "operating_unit": operating_unit,
            "head_of_expense": head_of_expense,
            "sub_head_of_expense": sub_head_of_expense,
            "type_of_expense": type_of_expense,
            "gl_code": account,
            "total_posted_amt": round(total_sum, 2)
        })

    final_output.sort(key=lambda x: (x.get("sequence_id") or 0, x.get("gl_code") or ""))

    return {
        "status": "success",
        "fiscal_year": fiscal_year,
        "data": final_output
    }


# * ==============================================================  PeopleSoft API - grouped actuals (YTD, GL codes collapsed)  =====================================================================================
# erp_actuals' OWN group_actuals_ytd - distinct from grouped_actuals.py's function of the same name. Also built on group_actuals_month_wise, but collapses all the way to one row per (unit, deptid, operating_unit, head/sub_head/type_of_expense, sequence_id) with the GL account AND accounting_period both dropped - the real actuals half of get_combined_actuals (phase_sheet.py), whose budget-only counterpart is get_budget_ytd_by_sequence.
@guest_api
def group_actuals_ytd(fiscal_year: str | int | None, accounting_period: str | int | None):
    month_wise = group_actuals_month_wise(fiscal_year, accounting_period)

    if month_wise.get("status") != "success":
        return {"status": month_wise.get("status", "failed"), "fiscal_year": fiscal_year, "data": []}

    month_wise_data = _scope_rows_to_allowed_units(month_wise.get("data", []), group_actuals_ytd)

    grouped = defaultdict(float)
    meta_by_key = {}

    for record in month_wise_data:
        key = (
            record.get("business_unit"),
            record.get("deptid"),
            record.get("operating_unit"),
            record.get("head_of_expense"),
            record.get("sub_head_of_expense"),
            record.get("type_of_expense"),
            record.get("sequence_id"),
        )
        grouped[key] += float(record.get("total_posted_amt") or 0)
        meta_by_key.setdefault(key, record.get("actuals_type_of_expenses"))

    final_output = []
    for (
        business_unit,
        deptid,
        operating_unit,
        head_of_expense,
        sub_head_of_expense,
        type_of_expense,
        sequence_id,
    ), total_sum in grouped.items():
        final_output.append({
            "sequence_id": sequence_id,
            "business_unit": business_unit,
            "deptid": deptid,
            "operating_unit": operating_unit,
            "head_of_expense": head_of_expense,
            "sub_head_of_expense": sub_head_of_expense,
            "type_of_expense": type_of_expense,
            "actuals_type_of_expenses": meta_by_key.get((
                business_unit, deptid, operating_unit, head_of_expense,
                sub_head_of_expense, type_of_expense, sequence_id,
            )) or type_of_expense,
            "total_posted_amt": round(total_sum, 2)
        })

    final_output.sort(key=lambda x: (x.get("sequence_id") or 0))

    return {
        "status": "success",
        "fiscal_year": fiscal_year,
        "data": final_output
    }


# * ==============================================================  PeopleSoft API - grouped actuals, month-wise (Expenses / GL code Mapping join)  =====================================================================================
# The real workhorse both group_actuals_by_gl_code and group_actuals_ytd above build on: takes group_actuals_by_dimension's raw per-GL-code rows, maps each GL account through "GL code Mapping" to its parent "Expenses" doc (head/sub_head/type_of_expense/sequence_id), and sums by (period, unit, deptid, operating_unit, account, ...expense fields) - a GL code with no mapping row, or whose mapped parent doesn't resolve to a real Expenses doc, is silently dropped from the output rather than erroring.
@guest_api
def group_actuals_month_wise(fiscal_year: str | int | None, accounting_period: str | int | None):
    erp_response = group_actuals_by_dimension(fiscal_year, accounting_period)

    if "message" in erp_response:
        erp_data = erp_response.get("message", {}).get("data", [])
    else:
        erp_data = erp_response.get("data", [])

    if not erp_data:
        return {
            "status": "success",
            "fiscal_year": fiscal_year,
            "accounting_period": accounting_period,
            "data": [],
            "count": 0
        }

    expenses = frappe.get_all(
        "Expenses",
        fields=[
            "name",
            "head_of_expense",
            "sub_head_of_expense",
            "type_of_expense",
            "sequence_id"
        ]
    )

    expense_lookup = {str(e.name): e for e in expenses}

    child_rows = frappe.get_all(
        "GL code Mapping",
        fields=["parent", "gl_code_map"]
    )

    gl_parent_map = {str(row.gl_code_map).strip(): str(row.parent) for row in child_rows}

    grouped = defaultdict(float)

    for record in erp_data:
        account = str(record.get("account", "")).strip()
        period = record.get("accounting_period")
        amount = float(record.get("posted_total_amt", 0) or 0)

        parent = gl_parent_map.get(account)
        if not parent:
            continue

        expense = expense_lookup.get(parent)
        if not expense:
            continue

        key = (
            period,
            record.get("business_unit"),
            record.get("deptid"),
            record.get("operating_unit"),
            account,
            expense.head_of_expense,
            expense.sub_head_of_expense,
            expense.type_of_expense,
            expense.sequence_id
        )

        grouped[key] += amount

    final_output = []

    for (
        period,
        business_unit,
        deptid,
        operating_unit,
        account,
        head_of_expense,
        sub_head_of_expense,
        type_of_expense,
        sequence_id
    ), total_sum in grouped.items():

        final_output.append({
            "sequence_id": sequence_id,
            "accounting_period": period,
            "account": account,
            "business_unit": business_unit,
            "deptid": deptid,
            "operating_unit": operating_unit,
            "head_of_expense": head_of_expense,
            "sub_head_of_expense": sub_head_of_expense,
            "type_of_expense": type_of_expense,
            "actuals_type_of_expenses": type_of_expense,
            "total_posted_amt": round(total_sum, 2)
        })

    final_output.sort(key=lambda x: (x.get("sequence_id") or 0))
    final_output = _scope_rows_to_allowed_units(final_output, group_actuals_month_wise)

    return {
        "status": "success",
        "fiscal_year": fiscal_year,
        "accounting_period": accounting_period,
        "data": final_output,
        "count": len(final_output)
    }


# * ==============================================================  Excel export for the ERP Actuals page  =====================================================================================
ERP_ACTUALS_EXPORT_METHODS = {
    "fetch_actuals_ytd": fetch_actuals_ytd,
    "fetch_actuals_month_wise": fetch_actuals_month_wise,
}


# Excel export for the ERP Actuals page: either exports client-supplied `rows` as-is (the table the user is already looking at), or re-fetches via fetch_actuals_ytd/fetch_actuals_month_wise keyed by method_key - the re-fetch path calls fn() as a plain internal Python call, so fn's own is_direct_http_call scoping never fires, meaning this function must (and does) re-scope the rows itself before writing the sheet.
@frappe.whitelist()
def export_actuals_excel(fiscal_year: str | int | None, accounting_period: str | int | None, rows: str | list | dict | None = None, method_key: str | None = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    if rows is not None:
        rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
    else:
        fn = ERP_ACTUALS_EXPORT_METHODS.get(method_key)
        if not fn:
            frappe.throw("Invalid export method")

        result = fn(fiscal_year=fiscal_year, accounting_period=accounting_period)

        if result.get("status") != "success":
            frappe.throw(result.get("error") or "ERP request failed")

        rows = result.get("data") or []
        # fn() is an INTERNAL call here (export_actuals_excel is the one
        # actually dispatched over HTTP, under its own cmd name) - fn's own
        # is_direct_http_call check never fires for this call path, so the
        # export would otherwise bypass the scoping just added to
        # fetch_actuals_ytd/fetch_actuals_month_wise and download every
        # unit's actuals regardless of the caller's own Finance user access.
        rows = _scope_rows_to_allowed_units(rows, export_actuals_excel)

    # fiscal_year is dropped — same as the on-screen table, it just repeats
    # the fiscal_year/accounting_period already shown for the whole export.
    columns = []
    for row in rows:
        for key in (row or {}).keys():
            if key != "fiscal_year" and key not in columns:
                columns.append(key)

    wb = Workbook()
    ws = wb.active
    ws.title = "ERP Actuals"

    header_fill = PatternFill("solid", fgColor="0076B6")
    header_font = Font(bold=True, color="FFFFFF")

    ws.append(columns)
    for col_idx in range(1, len(columns) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    # Amount columns get real Excel numbers (right-aligned, thousands separator);
    # code-like columns (account, deptid, accounting_period, ...) stay as text so
    # leading zeros / exact codes aren't mangled by Excel's numeric coercion.
    AMOUNT_COLUMNS = {"posted_total_amt"}
    AMOUNT_FORMAT = "#,##0.00;[Red]-#,##0.00"

    # Track the row number ourselves - openpyxl's ws.max_row rescans every
    # cell on each access, so reading it once per data row made this loop
    # O(n^2): a 30k+ row export took several minutes and was killed by the
    # web worker timeout before any file came back.
    amount_col_idxs = [idx for idx, col in enumerate(columns, start=1) if col in AMOUNT_COLUMNS]
    for row_idx, row in enumerate(rows, start=2):
        values = []
        for col in columns:
            value = row.get(col)
            if col == "is_adjustment":
                value = "True" if str(value).strip().lower() in ("1", "true", "yes") else "False"
            elif col in AMOUNT_COLUMNS:
                value = frappe.utils.flt(value)
            values.append(value)
        ws.append(values)
        for col_idx in amount_col_idxs:
            ws.cell(row=row_idx, column=col_idx).number_format = AMOUNT_FORMAT

    if "posted_total_amt" in columns:
        total = sum(frappe.utils.flt(row.get("posted_total_amt")) for row in rows)
        total_row = ["" for _ in columns]
        total_row[0] = "Total"
        total_row[columns.index("posted_total_amt")] = total
        ws.append(total_row)

        total_fill = PatternFill("solid", fgColor="EAF3FA")
        total_font = Font(bold=True, color="0076B6")
        for col_idx, col in enumerate(columns, start=1):
            cell = ws.cell(row=ws.max_row, column=col_idx)
            cell.fill = total_fill
            cell.font = total_font
            if col in AMOUNT_COLUMNS:
                cell.number_format = AMOUNT_FORMAT

    for col_idx, col in enumerate(columns, start=1):
        max_len = max([len(col)] + [len(str(r.get(col, "") or "")) for r in rows]) if rows else len(col)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 40)

    from budget_mis.api.drilldown_export import neutralize_formulas

    # Row values come straight from the request - keep any "=..." text as
    # text, never a live formula.
    neutralize_formulas(wb)
    stream = io.BytesIO()
    wb.save(stream)

    frappe.response["filename"] = f"ERP_Actuals_{fiscal_year}_P{accounting_period}.xlsx"
    frappe.response["filecontent"] = stream.getvalue()
    frappe.response["type"] = "binary"


# * ==============================================================  Old names kept for the Desk page (main/page/erp_actuals)  =====================================================================================
get_actuals_from_erp_prod = fetch_actuals_ytd
export_erp_actuals_excel = export_actuals_excel
