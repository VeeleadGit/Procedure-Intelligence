# Procedure Intelligence: Azure setup, handover for the SPFx team

Version `v1.1.0`. The customer installs the backend with the **Deploy to Azure** button in the [README](../README.md).
The backend then writes its URLs and key into the site's App Configuration list, and SPFx reads them from there.
SPFx makes no Azure calls and needs no extra permissions in its package.

## 1. What happens, in order

| # | Who | What | Time |
|---|---|---|---|
| 1 | SPFx | Creates the library, lists and columns (section 3) | Before deploying |
| 2 | Customer's Global Administrator | Clicks the button, enters the SharePoint site address, clicks Create. The template also grants the SharePoint permission | About 10 min |
| 3 | Backend | Tests itself, then fills in App Configuration | Usually within about 15 min |
| 4 | SPFx | Re-reads App Configuration and shows "Connected" | On refresh |

## 2. What SPFx needs to build
1. An **Azure setup** button, for site admins, that opens the README page.
2. The site address with a copy button, because the customer types it into the Azure form.
3. A **Check again** button that re-reads App Configuration.
4. The status:

| `azureSetup` row | Show |
|---|---|
| Missing | "Not connected" and the Azure setup button |
| `stage` is `done` | "Connected" and `templateVersion` |

## 3. Names that must exist
The backend finds these by web address, so the address must match exactly. The display name can be anything.

| Address in the site | Columns the backend needs |
|---|---|
| `Procedures` (library, one folder per equipment model) | **`AIProcessed`** (single line of text, not required) |
| `Lists/ProcedureSteps` | `PI_StepId`, `PI_ProcedureId`, `PI_Revision`, `PI_StepNo` (text), `PI_DisplayOrder` (number), `PI_RowType`, `PI_Description`, `PI_ExpectedResult`, `PI_Warning`, `PI_Approved` (yes/no), `PI_IsSample` (yes/no) |
| `Lists/ReviewerConversations` | `PI_FeedbackId` (lookup to Procedure Feedback), `PI_SenderRole`, `PI_Message`, `PI_CreatedDate` |
| `Lists/ProcedureFeedback` | `PI_CaseId`, `PI_ProcedureId`, `PI_Revision`, `PI_Comments`, `PI_Status` |
| `Lists/AppConfiguration` | `PI_ConfigKey` (text), `PI_ConfigValue` (multiple lines, plain text), `PI_Category` (choice, including `Plant AI` and `System`) |

**Action needed: SPFx does not create `AIProcessed` yet.** In the test install of 30 December 2026 it was the only missing
column, and it stopped the backend from filling in App Configuration. Add it where SPFx creates the `Procedures` library.
Use exactly `AIProcessed` as the internal name; the display name can be anything.

`PI_RowType` must accept `Step`, `Tool` and `SafetyCheck`.

## 4. Rows the backend writes
In `Lists/AppConfiguration`: the row name is in `PI_ConfigKey` and the JSON is in `PI_ConfigValue`.
The backend changes only the values below and keeps everything else in the row. Missing rows are created.

| Row | Values |
|---|---|
| `plantAi` | `functionUrl` (ends in `/api/feedback_steps`), `functionKey` |
| `AIExtract` | `functionUrl` (ends in `/api/process_library`), `functionKey` |
| `azureSetup` | See below |

```json
{
  "stage": "done",
  "apiBaseUrl": "https://func-procintel-ab12cd.azurewebsites.net/api",
  "functionAppName": "func-procintel-ab12cd",
  "functionAppResourceId": "/subscriptions/…/sites/func-procintel-ab12cd",
  "templateVersion": "v1.1.0",
  "installedAt": "2027-01-04T09:30:00Z",
  "updatedOn": "2027-01-04T09:45:00+00:00"
}
```

**The key:** anyone who can read this list can call the backend. Limit who can read it.

## 5. The API
All calls are `POST` with JSON and the header `x-functions-key: <functionKey>`, except the setup check.
The only allowed browser origin is the SharePoint host of the site entered at deployment.

### `POST {apiBaseUrl}/feedback_steps`: summary of a case's conversation
Changes nothing. Usual time: 2 to 20 seconds.
```json
{ "feedbackId": "FC-0010" }
```
```json
{
  "status": "success",
  "feedbackId": "FC-0010",
  "case": { "PI_CaseId": "FC-0010", "Title": "…", "PI_ProcedureId": "SOP-001", "PI_Revision": "A" },
  "summary": "What the issue was, in one or two sentences.",
  "steps": [ { "stepNo": 1, "by": "Technician", "action": "Reported that the fault came back." } ],
  "outcome": "Fixed",
  "messageCount": 8,
  "messages": [ { "date": "…", "role": "Technician", "message": "…" } ]
}
```
With no messages: `steps` is empty and `outcome` is "No conversation messages yet."

### `POST {apiBaseUrl}/suggest_resolution`: pre-fill "Revise the Document"
Changes nothing; SPFx saves the final Resolution Steps record. Usual time: 9 to 30 seconds.
```json
{ "feedbackId": "FC-0010" }
```
```json
{
  "status": "success",
  "feedbackId": "FC-0010",
  "recommendation": { "actionType": "UPDATE_STEP", "reason": "…", "rootCause": "…" },
  "suggestedChange": {
    "affectedStep": 1, "insertAfterStep": null, "newOrder": null,
    "title": "Verify login and access", "description": "…", "expectedResult": "…"
  },
  "context": {
    "feedbackItemId": "10", "procedureId": "SOP-001", "revision": "A", "modelId": null, "messageCount": 8,
    "currentSteps": [ { "stepNo": 1, "title": "…" } ]
  }
}
```

| `actionType` | Field to use |
|---|---|
| `ADD_STEP` | `insertAfterStep` (0 = before step 1) |
| `UPDATE_STEP`, `SPLIT_STEP`, `DELETE_STEP` | `affectedStep` |
| `REORDER_STEPS` | `newOrder`, the step numbers in their new order |
| `NO_CHANGE` | None. Show `reason`, which says what to ask the technician |

### `POST {apiBaseUrl}/process_library`: turn documents into steps
**Writes** rows to Procedure Steps with `PI_Approved` = No. A person must approve them.

| Body | Processes |
|---|---|
| `{ "documentUrl": "https://…" }` | One document in the Procedures library. **Use this one from SPFx** |
| `{ "folder": "Model A" }` | One folder |
| `{}` | The whole library. Can exceed the browser's time limit |

```json
{
  "status": "success", "message": null, "processedDocuments": 1,
  "details": [ {
    "folder": "Model A", "file": "SOP-008_RevA.docx", "markedProcessed": true,
    "procedureId": "SOP-008", "revision": "A", "stepsCreated": 14,
    "steps": [ { "stepId": "SOP-008.A.001", "title": "…", "rowType": "SafetyCheck" } ]
  } ]
}
```
- One document usually takes about a minute. Azure ends any web request after 230 seconds. If a call times out, re-read
  the document's `AIProcessed` value instead of calling again.
- `status` is `skipped`, with a `message`, when the document is already processed, locked, unreadable or not a procedure.
- Supported files: `.docx`, `.pdf` with real text (not scans), `.txt`, `.md`, `.csv`. Others are ignored.
- File names like `SOP-008_RevA.docx` set the procedure ID and revision.

| `AIProcessed` value | Meaning |
|---|---|
| Empty | Not processed yet |
| `AI processing` | Working, or stopped halfway; it is tried again on the next call |
| `AI processed over` | Done |
| `AI skipped: …` | Not a procedure, or too large. Clear the value to try again |

To process a changed document again, delete its old step rows first and clear `AIProcessed`. Otherwise steps are duplicated.

### `GET {apiBaseUrl}/setup/check`: what is ready and what is missing
```json
{ "ready": false, "version": "v1.1.0",
  "checks": [ { "name": "SharePoint site access", "ok": false, "detail": "Permission is not active yet. …" } ] }
```

## 6. Errors
Errors return `{ "status": "error", "message": "…" }`.

| Code | Meaning | Show |
|---|---|---|
| 400 | Wrong ID format or document link | The `message` |
| 401 | Missing or old key | "Connection expired." Re-read App Configuration and try once more |
| 404 | Case not found | The `message` |
| 500 | Backend problem | "Something went wrong. Try again." Details are in Application Insights |
| Timeout | AI took too long | "Still working." Then re-read the list |

## 7. Please check in SPFx
- **`PI_CaseId` must be unique.** We have seen a second case saved with the ID of the previous one. The backend then always
  opens the older case. Create the ID from the new item's own SharePoint ID.
- **An unknown `folder` returns success with 0 documents**, not an error. Check `processedDocuments`.

## 8. Test checklist
- [ ] New site: the library, lists and columns exist before the customer deploys.
- [ ] Before deploying: "Not connected" is shown.
- [ ] After step 2, with nothing else run: `azureSetup` appears and "Connected" is shown.
- [ ] Other values in `plantAi` and `AIExtract` are unchanged.
- [ ] Each API call works from the browser with the saved URL and key.
- [ ] A new document creates unapproved steps, and `AIProcessed` becomes `AI processed over`.
- [ ] A second call for the same document is skipped.
- [ ] A user without access to App Configuration sees a clear message.

## 9. Not yet verified
See [TEST-REPORT.md](TEST-REPORT.md). Main points: v1.1.0 installed by clicking through the portal form, and the SPFx web part reading the rows.

## 10. Please send back
- Confirmation that the names and column types in section 3 match what SPFx creates.
- Whether SPFx reads `functionUrl` and `functionKey` from these two rows, or needs other values.
- The result of the checklist.
