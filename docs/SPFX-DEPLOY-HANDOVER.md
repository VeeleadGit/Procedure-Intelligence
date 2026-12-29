# Procedure Intelligence: Azure setup, for the SPFx team

Version `v1.0.0`. The customer deploys from the button in the README. SPFx makes no Azure calls and needs no extra permissions.

## What SPFx does
1. Create the library, lists and columns before the customer deploys (names below).
2. Show an "Azure setup" button that opens the README page, and show the site address for the customer to copy.
3. Re-read the `App Configuration` list. A "Check again" button is enough.

## Rows the backend writes
List `Lists/AppConfiguration`, key in `PI_ConfigKey`, JSON in `PI_ConfigValue`. Only the values below are changed.

| Row | Values |
|---|---|
| `plantAi` | `functionUrl` = `…/api/feedback_steps`, `functionKey` |
| `AIExtract` | `functionUrl` = `…/api/process_library`, `functionKey` |
| `azureSetup` | `stage`, `apiBaseUrl`, `functionAppName`, `functionAppResourceId`, `templateVersion`, `installedAt`, `updatedOn` |

- `azureSetup` missing: show "Not connected". `stage` = `done`: show "Connected" with `templateVersion`.
- The "Revise the Document" call is `apiBaseUrl` + `/suggest_resolution`, with the same key.
- All calls are POST with the key in the `x-functions-key` header.

## Required names
| Address in the site | Columns the backend uses |
|---|---|
| `Procedures` | `AIProcessed` (text; the backend adds it if missing) |
| `Lists/ProcedureSteps` | `PI_StepId`, `PI_ProcedureId`, `PI_Revision`, `PI_StepNo`, `PI_DisplayOrder`, `PI_RowType`, `PI_Description`, `PI_ExpectedResult`, `PI_Warning`, `PI_Approved`, `PI_IsSample` |
| `Lists/ReviewerConversations` | `PI_FeedbackId` (lookup), `PI_SenderRole`, `PI_Message`, `PI_CreatedDate` |
| `Lists/ProcedureFeedback` | `PI_CaseId`, `PI_ProcedureId`, `PI_Revision`, `PI_Comments`, `PI_Status` |
| `Lists/AppConfiguration` | `PI_ConfigKey`, `PI_ConfigValue`, `PI_Category` |

## Not yet verified
- A complete install from the button into a clean subscription and test site.
- That the web part works with the rows as written by the backend.
