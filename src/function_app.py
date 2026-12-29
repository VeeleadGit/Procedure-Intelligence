import logging
import json
import re
import azure.functions as func
from core.graph_service import GraphService
from core.document_parser import DocumentParser
from core.ai_pipeline import AIPipeline, RESOLUTION_ACTIONS
from core.app_settings import finish_setup
from core.config import CONVERSATIONS_LIST, FEEDBACK_LIST, HOURLY_SCAN, PROCEDURE_STEPS_LIST

FEEDBACK_ID_PATTERN = re.compile(r"^FC-\d{1,10}$")
CASE_FIELDS = ["PI_CaseId", "Title", "PI_ProcedureId", "PI_Revision", "PI_Equipment", "PI_FeedbackType",
               "PI_Kind", "PI_FaultCodes", "PI_RootCause", "PI_Comments", "PI_Status", "PI_Severity"]

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

MAX_DOCUMENT_CHARS = 150_000  # ~40k tokens, well inside gpt-5-mini's context
SUPPORTED_EXTENSIONS = (".docx", ".pdf", ".txt", ".md", ".csv")
DEFAULT_REVISION = "A"        # used only when the document states no revision

def _ids_from_file(file_name: str):
    """'SOP-008_RevA.docx' -> ('SOP-008', 'A'). Either part is '' when the name does not contain it."""
    stem = file_name.rsplit(".", 1)[0]
    id_match = re.match(r"^([A-Za-z]{2,}[-_ ]?\d+)(?![\d])", stem)
    rev_match = re.search(r"(?:^|[-_ ])rev[-_ .]?([A-Za-z]|\d+(?:\.\d+)?)(?:$|[-_ ])", stem, re.IGNORECASE)
    proc_id = re.sub(r"[_ ]", "-", id_match.group(1)).upper() if id_match else ""
    return proc_id, (rev_match.group(1).upper() if rev_match else "")

def _file_stem_id(file_name: str) -> str:
    """Last resort: the file name without extension, made ID-safe."""
    return re.sub(r"[^A-Za-z0-9-]+", "-", file_name.rsplit(".", 1)[0]).strip("-")

def _id_part(value) -> str:
    """'PI-UM-001 (sample)' -> 'PI-UM-001'; 'Rev B' -> 'B'; drops notes and spaces from an ID value."""
    text = re.split(r"\s*\(", str(value or ""))[0].strip()
    text = re.sub(r"^rev(ision)?\.?\s*", "", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", "-", text)

def _skipped(folder_name: str, file_name: str, reason: str) -> dict:
    return {"folder": folder_name, "file": file_name, "skipped": reason, "stepsCreated": 0, "steps": []}

def process_file(graph: GraphService, ai: AIPipeline, folder_name: str, file: dict) -> dict:
    """Extract one library file, simplify it with AI, write its steps to SharePoint. Returns None if skipped."""
    file_name = file.get("name", "")
    file_id = file.get("id")

    if not file_name.lower().endswith(SUPPORTED_EXTENSIONS):
        logging.info(f"Skipping unsupported file type: {file_name}")
        return None

    # Check if file has already been processed
    metadata = graph.get_file_metadata(file_id)
    status = metadata.get("AIProcessed", "")

    if status and ("processed over" in status.lower() or status.lower().startswith("ai skipped")):
        logging.info(f"Skipping file already handled ({status}): {file_name}")
        return None

    # Claim the file before writing any rows. If SharePoint refuses (file locked / checked out),
    # skip it this run; otherwise rows would be written but the file never marked, and every
    # hourly run would add the same steps again.
    if not graph.mark_file_processed(file_id, status_text="AI processing"):
        logging.warning(f"Skipping {file_name}: file is locked, will retry next run.")
        return None

    logging.info(f"Processing new file: {file_name} in {folder_name}...")
    file_bytes = graph.download_file_bytes(file_id)
    raw_text = DocumentParser.extract_text(file_name, file_bytes)

    if not raw_text or raw_text.startswith("[Error"):
        logging.warning(f"Could not extract text from {file_name}")
        return None

    # Never send a cut-off document: the missing part would silently lose its steps.
    if len(raw_text) > MAX_DOCUMENT_CHARS:
        graph.mark_file_processed(file_id, status_text="AI skipped: document too large")
        logging.warning(f"Skipping {file_name}: {len(raw_text)} characters exceeds {MAX_DOCUMENT_CHARS}.")
        return _skipped(folder_name, file_name, "document too large")

    # Run AI extraction and simplification
    ai_result = ai.process_document(file_name, folder_name, raw_text)
    steps = ai_result.get("steps") or []
    if ai_result.get("isProcedure") is False or not steps:
        graph.mark_file_processed(file_id, status_text="AI skipped: not a procedure")
        logging.warning(f"Skipping {file_name}: no actionable procedure steps found.")
        return _skipped(folder_name, file_name, "not a procedure")

    # Library naming rule "SOP-008_RevA.docx" wins; then what the document states; never an AI guess.
    file_id_match, file_rev = _ids_from_file(file_name)
    proc_id = file_id_match or _id_part(ai_result.get("procedureId")) or _file_stem_id(file_name)
    revision = file_rev or _id_part(ai_result.get("revision")) or DEFAULT_REVISION

    created_steps = []
    for step_no, step in enumerate(steps, start=1):
        # "." separates the Step ID parts, so a revision like "1.0" is written as "1-0" inside the ID.
        step_id = f"{proc_id}.{revision.replace('.', '-')}.{step_no:03d}"

        step_payload = {
            "Title": step.get("title", f"Step {step_no}"),
            "PI_StepId": step_id,
            "PI_ProcedureId": proc_id,
            "PI_Revision": revision,
            "PI_StepNo": str(step_no),
            "PI_DisplayOrder": float(step_no),
            "PI_RowType": step.get("rowType", "Step"),
            "PI_Description": step.get("description", ""),
            "PI_ExpectedResult": step.get("expectedResult", ""),
            "PI_Warning": step.get("warning", ""),
            "PI_Approved": False,  # AI draft: a person approves it in SharePoint before it is used
            "PI_IsSample": False
        }

        graph.insert_procedure_step(step_payload)
        created_steps.append({
            "stepId": step_id,
            "title": step_payload["Title"],
            "rowType": step_payload["PI_RowType"]
        })

    # Mark file as completed in SharePoint library
    marked = graph.mark_file_processed(file_id, status_text="AI processed over")
    if not marked:
        logging.warning(f"Could not mark {file_name} as processed (file locked?). Set 'AI Processed' manually to avoid duplicates.")

    return {
        "folder": folder_name,
        "file": file_name,
        "markedProcessed": marked,
        "procedureId": proc_id,
        "revision": revision,
        "stepsCreated": len(created_steps),
        "steps": created_steps
    }

def run_ingestion_pipeline(target_folder_name: str = None) -> dict:
    """Core logic to scan library folders, extract text, simplify with AI, and write to SharePoint."""
    graph = GraphService()
    ai = AIPipeline()

    folders = graph.list_folders()
    results = []

    for folder in folders:
        folder_name = folder.get("name", "")
        folder_id = folder.get("id")

        if target_folder_name and folder_name.lower() != target_folder_name.lower():
            continue

        logging.info(f"Scanning folder: {folder_name}")
        for file in graph.list_files_in_folder(folder_id):
            result = process_file(graph, ai, folder_name, file)
            if result:
                results.append(result)

    return {
        "status": "success",
        "processedDocuments": sum(1 for r in results if not r.get("skipped")),
        "skippedDocuments": sum(1 for r in results if r.get("skipped")),
        "details": results
    }

def run_single_document(document_url: str) -> dict:
    """Process one document from the Procedures library, identified by its SharePoint URL."""
    graph = GraphService()
    file = graph.get_file_by_url(document_url)
    # parentReference.path looks like "/drives/<id>/root:/Dock leveller DL-6"
    folder_name = file.get("parentReference", {}).get("path", "").split("root:")[-1].strip("/")
    result = process_file(graph, AIPipeline(), folder_name, file)

    done = bool(result) and not result.get("skipped")
    return {
        "status": "success" if done else "skipped",
        "message": None if done else (f"Document skipped: {result['skipped']}." if result
                                      else "Document is already marked 'AI processed over' or has no readable text."),
        "processedDocuments": 1 if done else 0,
        "details": [result] if result else []
    }

def _load_case_and_messages(graph: GraphService, feedback_id: str):
    """Return (case fields or None, messages sorted oldest first) for one Feedback ID."""
    # The Feedback ID lookup stores the Procedure Feedback item id; find the case by its PI_CaseId.
    case = next((f for f in graph.get_list_items(graph.list_id(FEEDBACK_LIST))
                 if str(f.get("PI_CaseId", "")).upper() == feedback_id), None)
    case_item_id = case.get("id") if case else None

    # Match on the lookup column, or on the Title prefix ("FC-0008 — Technician") for older rows
    # where the lookup was never filled in.
    title_prefix = re.compile(rf"^{re.escape(feedback_id)}(?!\d)", re.IGNORECASE)
    messages = [
        {
            "date": row.get("PI_CreatedDate") or row.get("Created", ""),
            "role": row.get("PI_SenderRole", "Unknown"),
            "message": (row.get("PI_Message") or "").strip(),
        }
        for row in graph.get_list_items(graph.list_id(CONVERSATIONS_LIST))
        if (case_item_id and str(row.get("PI_FeedbackIdLookupId")) == str(case_item_id))
        or title_prefix.match(row.get("Title", ""))
    ]
    messages = sorted((m for m in messages if m["message"]), key=lambda m: m["date"])

    if not case and not messages:
        raise LookupError(f"Feedback ID {feedback_id} was not found.")
    return case, messages

def get_feedback_steps(feedback_id: str) -> dict:
    """Read every conversation row for one Feedback ID and summarise the steps taken. Nothing is stored."""
    case, messages = _load_case_and_messages(GraphService(), feedback_id)

    case_info = {k: case.get(k) for k in CASE_FIELDS if case.get(k)} if case else {}
    if messages:
        ai_result = AIPipeline().summarize_feedback(case_info, messages)
    else:
        ai_result = {"summary": "", "steps": [], "outcome": "No conversation messages yet."}

    return {
        "feedbackId": feedback_id,
        "case": case_info,
        "summary": ai_result.get("summary", ""),
        "steps": ai_result.get("steps", []),
        "outcome": ai_result.get("outcome", ""),
        "messageCount": len(messages),
        "messages": messages,
    }

def _revision(value) -> str:
    """'Rev A', 'rev a' and 'A' are the same revision."""
    return re.sub(r"^rev\.?\s*", "", str(value or "").strip(), flags=re.IGNORECASE).upper()

def suggest_resolution(feedback_id: str) -> dict:
    """AI suggestion for the 'Revise the Document' form, built from case + conversation + current steps. Nothing is stored."""
    graph = GraphService()
    case, messages = _load_case_and_messages(graph, feedback_id)
    if not case:
        raise LookupError(f"Feedback ID {feedback_id} has no Procedure Feedback record.")

    procedure_id = case.get("PI_ProcedureId", "")
    revision = _revision(case.get("PI_Revision"))

    # Current steps of this SOP revision in display order. When a step ID was loaded more than once,
    # the newest row is the current version (older batches of the same SOP are superseded).
    latest = {}
    for row in sorted(graph.get_list_items(graph.list_id(PROCEDURE_STEPS_LIST)), key=lambda r: r.get("Created", "")):
        if row.get("PI_ProcedureId") != procedure_id or _revision(row.get("PI_Revision")) != revision:
            continue
        if row.get("PI_IsSample") is True:
            continue
        latest[row.get("PI_StepId") or row.get("id")] = row
    steps = []
    for row in sorted(latest.values(), key=lambda r: float(r.get("PI_DisplayOrder") or 0)):
        steps.append({
            "stepNo": int(row["PI_StepNo"]) if str(row.get("PI_StepNo", "")).isdigit() else row.get("PI_StepNo"),
            "rowType": row.get("PI_RowType", "Step"),
            "title": row.get("Title", ""),
            "description": row.get("PI_Description", ""),
            "expectedResult": row.get("PI_ExpectedResult", ""),
        })

    context = {
        "feedbackId": feedback_id,
        "procedureId": procedure_id,
        "revision": revision,
        "modelId": case.get("PI_ModelId"),
        "feedback": {
            "title": case.get("Title", ""),
            "description": case.get("PI_Comments", ""),
            "equipment": case.get("PI_Equipment", ""),
            "feedbackType": case.get("PI_FeedbackType", ""),
            "reportedStep": case.get("PI_Step"),
            "triedSteps": case.get("PI_TriedSteps", ""),
            "faultCodes": case.get("PI_FaultCodes", ""),
            "rootCause": case.get("PI_RootCause", ""),
            "resolution": case.get("PI_Resolution", ""),
        },
        "conversation": [{"sender": m["role"], "message": m["message"]} for m in messages],
        "currentProcedure": {"steps": steps},
    }
    ai = AIPipeline().suggest_resolution(context)

    # Never pass through values the form can't use: unknown action types or step numbers that don't exist.
    rec = ai.get("recommendation") or {}
    change = ai.get("suggestedChange") or {}
    action = rec.get("actionType") if rec.get("actionType") in RESOLUTION_ACTIONS else "NO_CHANGE"
    step_numbers = {s["stepNo"] for s in steps}
    valid_step = lambda n: n if n in step_numbers else None
    after = change.get("insertAfterStep")

    return {
        "feedbackId": feedback_id,
        "recommendation": {
            "actionType": action,
            "reason": rec.get("reason", ""),
            "rootCause": rec.get("rootCause", ""),
        },
        "suggestedChange": {
            "affectedStep": valid_step(change.get("affectedStep")),
            "insertAfterStep": after if after == 0 or after in step_numbers else None,
            "newOrder": change.get("newOrder") if action == "REORDER_STEPS" else None,
            "title": change.get("title", ""),
            "description": change.get("description", ""),
            "expectedResult": change.get("expectedResult", ""),
        },
        # Context the SPFx form needs to save the Resolution Steps record (it is not stored here).
        "context": {
            "feedbackItemId": case.get("id"),
            "procedureId": procedure_id,
            "revision": revision,
            "modelId": case.get("PI_ModelId"),
            "messageCount": len(messages),
            "currentSteps": [{"stepNo": s["stepNo"], "title": s["title"]} for s in steps],
        },
    }

@app.route(route="suggest_resolution", methods=["POST"])
def suggest_resolution_trigger(req: func.HttpRequest) -> func.HttpResponse:
    """SPFx 'Revise the Document': POST {"feedbackId": "FC-0014"} -> AI-prefilled resolution suggestion (read-only)."""
    try:
        try:
            body = req.get_json()
        except ValueError:
            body = {}
        feedback_id = str((body if isinstance(body, dict) else {}).get("feedbackId", "")).strip().upper()
        if not FEEDBACK_ID_PATTERN.match(feedback_id):
            return _json_response({"status": "error", "message": "feedbackId must look like FC-0014."}, 400)
        return _json_response({"status": "success", **suggest_resolution(feedback_id)}, 200)
    except LookupError as e:
        return _json_response({"status": "error", "message": str(e)}, 404)
    except Exception as e:
        logging.error(f"Error building resolution suggestion: {e}", exc_info=True)
        return _json_response({"status": "error", "message": "Could not build the suggestion. See Application Insights logs."}, 500)

@app.route(route="feedback_steps", methods=["POST"])
def feedback_steps_trigger(req: func.HttpRequest) -> func.HttpResponse:
    """SPFx button: POST {"feedbackId": "FC-0010"} -> live summary and steps (read-only)."""
    try:
        try:
            body = req.get_json()
        except ValueError:
            body = {}
        feedback_id = str((body if isinstance(body, dict) else {}).get("feedbackId", "")).strip().upper()
        if not FEEDBACK_ID_PATTERN.match(feedback_id):
            return _json_response({"status": "error", "message": "feedbackId must look like FC-0010."}, 400)
        return _json_response({"status": "success", **get_feedback_steps(feedback_id)}, 200)
    except LookupError as e:
        return _json_response({"status": "error", "message": str(e)}, 404)
    except Exception as e:
        logging.error(f"Error building feedback steps: {e}", exc_info=True)
        return _json_response({"status": "error", "message": "Could not build the steps. See Application Insights logs."}, 500)

def _json_response(payload: dict, status_code: int) -> func.HttpResponse:
    return func.HttpResponse(body=json.dumps(payload, indent=2, ensure_ascii=False),
                             mimetype="application/json", status_code=status_code)

@app.timer_trigger(schedule="0 0 * * * *", arg_name="timer", run_on_startup=False)
def process_library_hourly(timer: func.TimerRequest) -> None:
    """Every hour (on the hour, UTC): scan all folders and process new documents."""
    if not HOURLY_SCAN:
        logging.info("Hourly scan is turned off (HOURLY_SCAN).")
        return
    logging.info("Hourly scan of the Procedures library started.")
    summary = run_ingestion_pipeline()
    for item in summary["details"]:
        if item.get("skipped"):
            logging.info(f"[{item['folder']}] {item['file']} -> skipped: {item['skipped']}")
        else:
            logging.info(f"[{item['folder']}] {item['file']} -> {item['stepsCreated']} steps, markedProcessed={item['markedProcessed']}")
    logging.info(f"Hourly scan finished: {summary['processedDocuments']} document(s) processed.")

@app.route(route="process_library", methods=["POST"])
def process_library_trigger(req: func.HttpRequest) -> func.HttpResponse:
    logging.info("Triggered process_library Azure Function.")
    try:
        try:
            body = req.get_json()
        except ValueError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        folder_filter = req.params.get("folder") or body.get("folder")
        document_url = req.params.get("documentUrl") or body.get("documentUrl")

        if document_url:
            if not isinstance(document_url, str) or not document_url.startswith("https://") or len(document_url) > 2000:
                raise ValueError("documentUrl must be an https SharePoint link.")
            summary = run_single_document(document_url)
        else:
            summary = run_ingestion_pipeline(target_folder_name=folder_filter)
        return func.HttpResponse(
            body=json.dumps(summary, indent=2),
            mimetype="application/json",
            status_code=200
        )
    except ValueError as e:
        return func.HttpResponse(
            body=json.dumps({"status": "error", "message": str(e)}),
            mimetype="application/json",
            status_code=400
        )
    except Exception as e:
        logging.error(f"Error processing library: {e}", exc_info=True)
        return func.HttpResponse(
            body=json.dumps({"status": "error", "message": "Processing failed. See Application Insights logs for details."}),
            mimetype="application/json",
            status_code=500
        )


@app.route(route="setup/check", methods=["GET"])
def setup_check(req: func.HttpRequest) -> func.HttpResponse:
    """What is ready and what is missing, in plain words. Also finishes the setup when it can."""
    return _json_response(finish_setup(include_ai=True), 200)

@app.timer_trigger(schedule="0 */5 * * * *", arg_name="timer", run_on_startup=False)
def finish_setup_timer(timer: func.TimerRequest) -> None:
    """Every 5 minutes: once site access is granted, save this app's URLs and key in App Configuration."""
    result = finish_setup(include_ai=False)
    for check in result["checks"]:
        logging.info(f"Setup: {check['name']}: {'ok' if check['ok'] else 'NOT READY'} - {check['detail']}")
