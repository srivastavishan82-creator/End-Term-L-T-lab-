# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false, reportUnknownVariableType=false
"""Supabase database client and data persistence service for EduShield AI."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, cast

# Load from environment with provided defaults
SUPABASE_URL = (
    os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    or os.getenv("SUPABASE_URL")
    or "https://wwkbiqghvjwftgnlxigo.supabase.co"
).rstrip("/")

SUPABASE_KEY = (
    os.getenv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
    or os.getenv("SUPABASE_KEY")
    or "sb_publishable_FuuVZ3_B9PAsyRQkqeUn4g_p63Vkq0c"
)


def _supabase_request(
    endpoint: str,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | list[dict[str, Any]] | None = None,
    prefer: str = "return=representation",
) -> tuple[int, Any]:
    """Execute direct PostgREST HTTP request against Supabase REST API."""
    base_url = f"{SUPABASE_URL}/rest/v1/{endpoint.lstrip('/')}"
    if params:
        query_string = urllib.parse.urlencode(params)
        base_url = f"{base_url}?{query_string}"

    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Prefer": prefer,
        "User-Agent": "EduShield-AI/1.0",
    }

    req_body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(base_url, data=req_body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.status
            resp_bytes = response.read()
            if not resp_bytes:
                return status, None
            try:
                return status, json.loads(resp_bytes.decode("utf-8"))
            except json.JSONDecodeError:
                return status, resp_bytes.decode("utf-8")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        try:
            parsed_err = json.loads(err_body)
        except json.JSONDecodeError:
            parsed_err = {"message": err_body}
        return exc.code, parsed_err
    except Exception as exc:
        return 500, {"error": str(exc)}


def check_supabase_health() -> dict[str, Any]:
    """Verify Supabase connection and table availability."""
    auth_ok = False
    try:
        auth_req = urllib.request.Request(
            f"{SUPABASE_URL}/auth/v1/health",
            headers={"apikey": SUPABASE_KEY, "User-Agent": "EduShield-AI/1.0"},
            method="GET",
        )
        with urllib.request.urlopen(auth_req, timeout=8) as auth_resp:
            auth_ok = auth_resp.status == 200
    except Exception:
        auth_ok = False

    table_checks: dict[str, bool] = {}
    permission_denied = False
    for tbl in ["user_profiles", "dataset_uploads", "student_records", "student_interventions", "cleaning_audit_logs"]:
        status, resp = _supabase_request(f"{tbl}?select=id&limit=1")
        if status == 401 and isinstance(resp, dict) and resp.get("code") == "42501":
            permission_denied = True
        table_checks[tbl] = status == 200

    all_tables_ready = all(table_checks.values())
    return {
        "connected": auth_ok,
        "supabase_url": SUPABASE_URL,
        "auth_service": "online" if auth_ok else "unreachable",
        "tables_ready": all_tables_ready,
        "permission_denied": permission_denied,
        "tables": table_checks,
    }


def save_dataset_upload_cohort(
    filename: str,
    imputation_method: str,
    dedup_mode: str,
    summary: dict[str, Any],
    students: list[dict[str, Any]],
    audit_diffs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Save an entire cleaned cohort batch to dataset_uploads and student_records in Supabase."""
    high_count = sum(1 for s in students if s.get("risk_tier") == "High Risk")
    med_count = sum(1 for s in students if s.get("risk_tier") == "Medium Risk")
    low_count = sum(1 for s in students if s.get("risk_tier") == "Low Risk")
    total_st = len(students)
    retention_forecast = round((low_count / total_st * 100), 2) if total_st > 0 else 100.0

    upload_payload = {
        "file_name": filename,
        "raw_rows": int(summary.get("raw_rows", total_st)),
        "clean_rows": int(summary.get("clean_rows", total_st)),
        "duplicates_removed": int(summary.get("duplicates_removed_count", 0)),
        "scale_conversions": int(summary.get("scale_conversions_count", 0)),
        "cells_imputed": int(summary.get("cells_imputed_count", 0)),
        "fee_fixes": int(summary.get("fee_fixes_count", 0)),
        "data_quality_before": float(summary.get("data_quality_before_pct", 0.0) or 0.0),
        "data_quality_after": float(summary.get("data_quality_after_pct", 0.0) or 0.0),
        "imputation_method": imputation_method,
        "dedup_mode": dedup_mode,
        "high_risk_count": high_count,
        "medium_risk_count": med_count,
        "low_risk_count": low_count,
        "retention_forecast_pct": retention_forecast,
    }

    up_status, up_resp = _supabase_request("dataset_uploads", method="POST", data=upload_payload)
    upload_id = None
    if up_status in (200, 201) and isinstance(up_resp, list) and len(up_resp) > 0:
        upload_id = up_resp[0].get("id")

    # Format student records for insertion
    student_rows: list[dict[str, Any]] = []
    for s in students:
        bd = s.get("factor_breakdown") or {}
        rec: dict[str, Any] = {
            "student_id": str(s.get("student_id", "")),
            "student_name": str(s.get("student_name", "")),
            "grade_level": str(s.get("grade_level", "")),
            "attendance_pct": float(s.get("attendance_pct", 0.0) or 0.0),
            "attendance_imputed": bool(s.get("attendance_imputed", False)),
            "marks_pct": float(s.get("marks_pct", 0.0) or 0.0),
            "marks_imputed": bool(s.get("marks_imputed", False)),
            "detected_scale": str(s.get("detected_scale", "PERCENTAGE")),
            "letter_grade": str(s.get("letter_grade", "B")),
            "gpa4": float(s.get("gpa4", 0.0) or 0.0),
            "fee_due": float(s.get("fee_due", 0.0) or 0.0),
            "fee_status": str(s.get("fee_status", "PAID")),
            "fee_reconciled": bool(s.get("fee_reconciled", False)),
            "dropout_probability_pct": float(s.get("dropout_probability_pct", 0.0) or 0.0),
            "risk_tier": str(s.get("risk_tier", "Low Risk")),
            "primary_driver": str(s.get("primary_driver", "")),
            "factor_attendance_share": float(bd.get("attendance_share", 0.0) or 0.0),
            "factor_academic_share": float(bd.get("academic_share", 0.0) or 0.0),
            "factor_fee_share": float(bd.get("fee_share", 0.0) or 0.0),
            "risk_drivers": s.get("risk_drivers", []),
            "recommended_interventions": s.get("recommended_interventions", []),
            "lineage": s.get("lineage", {}),
            "is_manual_entry": False,
        }
        if upload_id:
            rec["upload_id"] = upload_id
        student_rows.append(rec)

    inserted_count = 0
    if student_rows:
        chunk_size = 50
        for i in range(0, len(student_rows), chunk_size):
            chunk = student_rows[i : i + chunk_size]
            st_status, st_resp = _supabase_request("student_records", method="POST", data=chunk)
            if st_status in (200, 201) and isinstance(st_resp, list):
                inserted_count += len(st_resp)

    return {
        "success": bool(inserted_count > 0 or upload_id is not None),
        "upload_id": upload_id,
        "records_saved": inserted_count,
        "total_cohort": len(students),
        "status_code": up_status,
        "error": up_resp if (up_status not in (200, 201) and inserted_count == 0) else None,
    }


def save_single_student_prediction(student_data: dict[str, Any], lineage: dict[str, Any] | None = None) -> dict[str, Any]:
    """Persist an individual student manual prediction into Supabase student_records."""
    bd = student_data.get("factor_breakdown") or {}
    row = {
        "student_id": str(student_data.get("student_id", "")),
        "student_name": str(student_data.get("student_name", "")),
        "grade_level": str(student_data.get("grade_level", "")),
        "attendance_pct": float(student_data.get("attendance_pct", 0.0) or 0.0),
        "attendance_imputed": bool(student_data.get("attendance_imputed", False)),
        "marks_pct": float(student_data.get("marks_pct", 0.0) or 0.0),
        "marks_imputed": bool(student_data.get("marks_imputed", False)),
        "gpa4": float(student_data.get("gpa4", 0.0) or 0.0),
        "letter_grade": str(student_data.get("letter_grade", "B")),
        "detected_scale": str(student_data.get("detected_scale", "PERCENTAGE")),
        "fee_due": float(student_data.get("fee_due", 0.0) or 0.0),
        "fee_status": str(student_data.get("fee_status", "PAID")),
        "fee_reconciled": bool(student_data.get("fee_reconciled", False)),
        "dropout_probability_pct": float(student_data.get("dropout_probability_pct", 0.0) or 0.0),
        "risk_tier": str(student_data.get("risk_tier", "Low Risk")),
        "primary_driver": str(student_data.get("primary_driver", "")),
        "factor_attendance_share": float(bd.get("attendance_share", 0.0) or 0.0),
        "factor_academic_share": float(bd.get("academic_share", 0.0) or 0.0),
        "factor_fee_share": float(bd.get("fee_share", 0.0) or 0.0),
        "risk_drivers": student_data.get("risk_drivers", []),
        "recommended_interventions": student_data.get("recommended_interventions", []),
        "lineage": lineage or {},
        "is_manual_entry": True,
    }

    status, resp = _supabase_request("student_records", method="POST", data=row)
    record_id = None
    if status in (200, 201) and isinstance(resp, list) and len(resp) > 0:
        record_id = resp[0].get("id")

    return {
        "success": status in (200, 201),
        "record_id": record_id,
        "status_code": status,
        "error": resp if status not in (200, 201) else None,
    }


def fetch_saved_students(
    limit: int = 150,
    risk_tier: str | None = None,
    grade_level: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve saved student cohort records from Supabase."""
    params: dict[str, Any] = {
        "select": "*",
        "order": "created_at.desc",
        "limit": str(limit),
    }
    if risk_tier and risk_tier != "ALL":
        params["risk_tier"] = f"eq.{risk_tier}"
    if grade_level and grade_level != "ALL":
        params["grade_level"] = f"eq.{grade_level}"

    status, resp = _supabase_request("student_records", params=params)
    if status == 200 and isinstance(resp, list):
        return cast(list[dict[str, Any]], resp)
    return []


def save_intervention_note(
    student_id: str,
    action_type: str,
    notes: str,
    advisor_id: str = "FAC-2026",
    student_name: str | None = None,
    student_record_id: str | None = None,
) -> dict[str, Any]:
    """Record an advisor intervention note in Supabase."""
    payload: dict[str, Any] = {
        "student_id": student_id,
        "advisor_id": advisor_id,
        "action_type": action_type,
        "notes": notes,
        "status": "In Progress",
    }
    if student_name:
        payload["student_name"] = student_name
    if student_record_id:
        payload["student_record_id"] = student_record_id

    status, resp = _supabase_request("student_interventions", method="POST", data=payload)
    intervention_id = None
    if status in (200, 201) and isinstance(resp, list) and len(resp) > 0:
        intervention_id = resp[0].get("id")

    return {
        "success": status in (200, 201),
        "intervention_id": intervention_id,
        "status_code": status,
    }


def fetch_student_interventions(student_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Fetch intervention history for a student or entire cohort."""
    params: dict[str, Any] = {
        "select": "*",
        "order": "created_at.desc",
        "limit": str(limit),
    }
    if student_id:
        params["student_id"] = f"eq.{student_id}"

    status, resp = _supabase_request("student_interventions", params=params)
    if status == 200 and isinstance(resp, list):
        return cast(list[dict[str, Any]], resp)
    return []
