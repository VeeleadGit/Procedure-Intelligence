"""Finishes the install from inside the Function App: reports what is missing, and writes this app's
URLs and key into the site's App Configuration list, where the SPFx app reads them."""
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import requests
from core import config
from core.ai_pipeline import AIPipeline
from core.graph_service import GraphService
from core.identity import managed_identity_token

GRAPH = "https://graph.microsoft.com/v1.0"
SETUP_ROW = "azureSetup"

# Columns the code reads or writes. AIProcessed is created here when it is missing.
REQUIRED_COLUMNS = {
    config.PROCEDURES_LIBRARY: ["AIProcessed"],
    config.PROCEDURE_STEPS_LIST: ["PI_StepId", "PI_ProcedureId", "PI_Revision", "PI_StepNo", "PI_DisplayOrder", "PI_RowType",
                                  "PI_Description", "PI_ExpectedResult", "PI_Warning", "PI_Approved", "PI_IsSample"],
    config.CONVERSATIONS_LIST: ["PI_FeedbackId", "PI_SenderRole", "PI_Message", "PI_CreatedDate"],
    config.FEEDBACK_LIST: ["PI_CaseId", "PI_ProcedureId", "PI_Revision", "PI_Comments", "PI_Status"],
    config.APP_CONFIG_LIST: ["PI_ConfigKey", "PI_ConfigValue", "PI_Category"],
}

# Used only when SPFx has not created the row yet; an existing row keeps all its other values.
NEW_ROW_VALUES = {
    "plantAi": {"category": "Plant AI", "value": {"provider": "Azure OpenAI"}},
    "AIExtract": {"category": "System", "value": {"enabled": True, "provider": "Azure Function", "autoExtract": True,
                                                  "fallbackToBrowser": False, "supportedExtensions": ["docx", "pdf"]}},
    SETUP_ROW: {"category": "System", "value": {}},
}


def _own_function_key() -> str:
    """This app's default function key, read with its own identity (never the master key)."""
    resp = requests.post(f"https://management.azure.com{config.FUNCTION_APP_RESOURCE_ID}/host/default/listkeys?api-version=2024-04-01",
                         headers={"Authorization": f"Bearer {managed_identity_token('https://management.azure.com')}"}, timeout=60)
    resp.raise_for_status()
    return resp.json()["functionKeys"]["default"]


def _read_rows(graph: GraphService) -> Dict[str, Dict[str, Any]]:
    return {r["PI_ConfigKey"]: r for r in graph.get_list_items(graph.list_id(config.APP_CONFIG_LIST)) if r.get("PI_ConfigKey")}


def _parse(row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not row or not (row.get("PI_ConfigValue") or "").strip():
        return {}
    value = json.loads(row["PI_ConfigValue"])     # a damaged row raises: never overwrite what we cannot read
    if not isinstance(value, dict):
        raise ValueError(f"The '{row['PI_ConfigKey']}' row in App Configuration is not a JSON object.")
    return value


def _merge_row(graph: GraphService, rows: Dict[str, Dict[str, Any]], key: str, changes: Dict[str, Any]) -> bool:
    """Set only the given values in one row. Returns True when something was written."""
    row = rows.get(key)
    current = _parse(row)
    if row and all(current.get(k) == v for k, v in changes.items()):
        return False
    value = json.dumps({**(current if row else NEW_ROW_VALUES[key]["value"]), **changes}, ensure_ascii=False)
    url = f"{GRAPH}/sites/{graph.site_id}/lists/{graph.list_id(config.APP_CONFIG_LIST)}/items"
    if row:
        resp = requests.patch(f"{url}/{row['id']}/fields", headers=graph._headers(), json={"PI_ConfigValue": value}, timeout=30)
    else:
        fields = {"Title": key, "PI_ConfigKey": key, "PI_ConfigValue": value, "PI_Category": NEW_ROW_VALUES[key]["category"]}
        resp = requests.post(url, headers=graph._headers(), json={"fields": fields}, timeout=30)
    resp.raise_for_status()
    return True


def save_app_settings(graph: GraphService) -> str:
    """Fill App Configuration with this app's URLs and key. Safe to run again and again."""
    if not config.FUNCTION_APP_RESOURCE_ID:
        raise RuntimeError("FUNCTION_APP_RESOURCE_ID is not set, so this app cannot save its own settings.")
    rows = _read_rows(graph)
    setup = _parse(rows.get(SETUP_ROW))
    # The newest install owns the rows, so two installs on one site never overwrite each other in turns.
    if setup.get("installedAt", "") > config.INSTALLED_AT:
        return f"Not saved: a newer install ({setup.get('functionAppName')}) is connected to this site."

    base = f"https://{os.environ['WEBSITE_HOSTNAME']}/api"
    key = _own_function_key()
    changed = [
        _merge_row(graph, rows, "plantAi", {"functionUrl": f"{base}/feedback_steps", "functionKey": key}),
        _merge_row(graph, rows, "AIExtract", {"functionUrl": f"{base}/process_library", "functionKey": key}),
    ]
    setup_values = {"stage": "done", "apiBaseUrl": base, "functionAppName": config.FUNCTION_APP_RESOURCE_ID.split("/")[-1],
                    "functionAppResourceId": config.FUNCTION_APP_RESOURCE_ID, "templateVersion": config.TEMPLATE_VERSION,
                    "installedAt": config.INSTALLED_AT}
    if any(changed) or any(setup.get(k) != v for k, v in setup_values.items()):
        # Written last: "done" only appears once the other rows are in place.
        _merge_row(graph, rows, SETUP_ROW, {**setup_values, "updatedOn": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        return "Saved in App Configuration."
    return "App Configuration is up to date."


def _check_columns(graph: GraphService, path: str) -> str:
    url = f"{GRAPH}/sites/{graph.site_id}/lists/{graph.list_id(path)}/columns"
    resp = requests.get(url + "?$top=500", headers=graph._headers(), timeout=30)
    resp.raise_for_status()
    missing = [c for c in REQUIRED_COLUMNS[path] if c not in {x["name"] for x in resp.json()["value"]}]
    if missing == ["AIProcessed"]:
        requests.post(url, headers=graph._headers(), timeout=30,
                      json={"name": "AIProcessed", "displayName": "AI Processed", "text": {}}).raise_for_status()
        return "Found. Added the AI Processed column."
    if missing:
        raise RuntimeError(f"Missing columns: {', '.join(missing)}. Run the setup in the Procedure Intelligence SharePoint app first.")
    return "Found, with all columns."


def _explain(error: Exception) -> str:
    status = getattr(getattr(error, "response", None), "status_code", None)
    if status in (401, 403):
        return "Permission is not active yet. Run site-access.ps1 if you have not, then wait 5 to 10 minutes."
    if status:
        return f"The service answered with error {status}. Details are in Application Insights."
    return str(error) if isinstance(error, (RuntimeError, LookupError, ValueError)) else "Failed. Details are in Application Insights."


def finish_setup(include_ai: bool) -> Dict[str, Any]:
    """Run every check in order, then save the settings when SharePoint is ready."""
    graph = GraphService()
    checks = []

    def run(name, action) -> bool:
        try:
            detail, ok = action(), True
        except Exception as e:
            logging.warning(f"Setup check '{name}' failed: {e}")
            detail, ok = _explain(e), False
        checks.append({"name": name, "ok": ok, "detail": detail})
        return ok

    if run("SharePoint site access", lambda: f"Connected ({graph.site_id.split(',')[0]})."):
        columns_ok = [run(path, lambda p=path: _check_columns(graph, p)) for path in REQUIRED_COLUMNS]
        if all(columns_ok):
            run("App settings saved to SharePoint", lambda: save_app_settings(graph))
    if include_ai:
        run("AI model", lambda: AIPipeline().check())
    return {"ready": all(c["ok"] for c in checks), "version": config.TEMPLATE_VERSION, "checks": checks}
