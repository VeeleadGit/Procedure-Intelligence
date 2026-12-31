# How the setup works

## What is in this repo

| Path | Purpose |
|---|---|
| `README.md` | Customer guide |
| `installer/` | The setup page, published at `https://veeleadgit.github.io/Procedure-Intelligence/installer/` |
| `infra/main.bicep`, `infra/azuredeploy.json` | The template: Azure resources only (source and compiled) |
| `infra/release.json` | Repo name and version |
| `src/` | The Azure Functions code (Python 3.11) |
| `tests/` | Automated tests. `installer_page_check.py` runs the setup page in a browser |
| `.github/workflows/release.yml` | On a version tag: tests, `app.zip`, and the setup page |

## What the setup page does

| # | Step | Detail |
|---|---|---|
| 1 | Checks | Global Administrator, Owner of the subscription, all lists and columns. Stops before changing anything |
| 2 | Azure resources | Deploys the template with `installCode` off |
| 3 | SharePoint access | Checks that the install is ours, then gives the app's identity `Sites.Selected` and `write` on this one site. Adds the `AIProcessed` column |
| 4 | App code | Deploys the same template again with `installCode` on |
| 5 | Test | Calls the app's setup check, which tests SharePoint and the AI model and then writes App Configuration |
| 6 | Clean up | Removes the all-sites permission that v1.1.0 and older gave |

**Why access comes before the code:** Azure keeps an app's sign-in for hours. An app that starts before it has access stays locked out.

**Why not the Azure portal or SPFx itself:** both use a Microsoft sign-in that may not grant permissions, so Entra ID answers
`Authorization_RequestDenied`, even for a Global Administrator. The page uses our own app, "Contract AI Installer".

## What Azure creates

| Resource | Purpose |
|---|---|
| Function App (Flex Consumption) | Runs the code |
| Storage account | Holds the code package and timer state; no access keys |
| Azure OpenAI with one model | Reads documents and conversations; no API keys |
| Application Insights and Log Analytics | Logs, kept 30 days |
| Role assignments and one small custom role | Let the app use its own storage, AI, logs and function key |

## Functions

| Function | Trigger | Purpose |
|---|---|---|
| `process_library_trigger` | `POST /api/process_library` | Documents into steps |
| `feedback_steps_trigger` | `POST /api/feedback_steps` | Conversation summary |
| `suggest_resolution_trigger` | `POST /api/suggest_resolution` | Suggested procedure change |
| `setup_check` | `GET /api/setup/check` | What is ready and what is missing; finishes the setup when it can |
| `process_library_hourly` | Every hour | Library scan, only if `hourlyScan` is on (off by default) |
| `finish_setup_timer` | Every 5 minutes | Keeps App Configuration correct, for example when the key changes |

## Security
- No passwords or secrets in the page, the repo or the app settings. The app signs in with its own Azure identity.
- The admin's sign-in stays in their browser. The page talks only to Microsoft and to the installed app.
- "Contract AI Installer" asks for broad rights, because granting access needs them. They work only while the admin is signed in
  on the page. A customer can remove it afterwards under Entra ID > Enterprise applications; the installed app keeps working.
- The function key is stored in App Configuration, because the SharePoint app reads it there. Limit who can read that list.

## Publishing a version
1. Change `tag` in `infra/release.json`, and `templateUrl` and `templateVersion` in `installer/installer.config.json`.
2. Run `az bicep build --file infra/main.bicep --outfile infra/azuredeploy.json`, then the tests and `tests/installer_page_check.py`.
3. Commit, push, then push a tag with the same name, for example `v1.2.1`.
4. Wait until the **release** workflow is green. It publishes `app.zip` and the setup page.

Set up once: GitHub **Settings > Pages > Deploy from a branch > gh-pages**, and the page's `redirect.html` address as a
single-page application redirect address in "Contract AI Installer".
