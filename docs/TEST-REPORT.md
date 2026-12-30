# Test report, v1.0.0 (before the first real deployment)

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

## Not tested yet
- Deploying from the button: the portal form, code install and start in Azure
- `site-access.ps1` with a Global Administrator
- The app reading its own key and writing App Configuration on a real site
- Adding the `AIProcessed` column on a site without it
- The two timers running in Azure
- The SPFx web part reading the new rows

## Seen once
Azure rejected a new AI account in one subscription as "unusual activity". The same template passed before and after. If a
customer sees it, they open an Azure support request with the tracking ID from the message.

Run the automated tests: `pip install -r src/requirements.txt`, then `python -m unittest discover -s tests`.
