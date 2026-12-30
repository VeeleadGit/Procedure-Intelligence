# Test report, v1.1.0

| Area | How it was tested | Result |
|---|---|---|
| App starts, web functions load | Azure Functions host on a PC | Pass |
| Site and lists found from the site address only | Real SharePoint site, read-only | Pass |
| `setup/check` | Same; reports each list, its columns and the AI model | Pass |
| `feedback_steps`, `suggest_resolution` | Real cases, answers compared with the conversations | Pass |
| `process_library`: finished document, bad link | Real site | Pass |
| Extraction quality | One procedure (all actions found) and one blank template (skipped); nothing saved | Pass |
| Steps saved unapproved, file marked; locked, finished and unsupported files skipped | Automated tests, simulated SharePoint | Pass |
| App Configuration: new rows, other values kept, changed key, newer install wins, damaged row untouched | Automated tests, simulated SharePoint | Pass |
| Template accepted by Azure | `az deployment group validate`, default and changed options | Pass |
| Code package | Built with Linux libraries | Pass |

## Real deployment of v1.0.0
The portal form, all Azure resources, the code install and the AI model worked. App Configuration stayed empty, because v1.0.0
needed a separate command for SharePoint access. v1.1.0 grants that access in the template.

## Real deployment of v1.1.0 (30 December 2026)
Deployed from the published template with Azure CLI, as a Global Administrator who is Owner of the subscription.

| Test | Result |
|---|---|
| All resources and the code install | Pass, about 14 minutes |
| SharePoint permission granted by the template, no command run | Pass |
| App Configuration filled in by the timer | Pass, after the `AIProcessed` column was added by hand. SPFx had not created it |
| `process_library`, one `.txt` document | Pass: 7 correct rows, unapproved, file marked. A second call was skipped |
| `feedback_steps`, one case with three messages | Pass: correct summary, steps and outcome |
| `suggest_resolution`, same case | Pass: suggested the missing step |
| Call without a key | Refused (401) |
| Browser access | The site's SharePoint host is allowed, another origin is not |

## Not tested yet
- v1.1.0 through the portal form (the form worked in v1.0.0)
- The SPFx web part reading the new rows
- `process_library` on this install with `.docx` and `.pdf` files
- The hourly scan, which is off by default
- An install in another company's tenant
- `site-access.ps1` (optional, limits the app to one site)

## Seen once
Azure rejected a new AI account in one subscription as "unusual activity". The same template passed before and after. If a
customer sees it, they open an Azure support request with the tracking ID from the message.

Run the automated tests: `pip install -r src/requirements.txt`, then `python -m unittest discover -s tests`.
