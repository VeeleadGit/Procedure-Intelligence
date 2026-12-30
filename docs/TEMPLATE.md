# How the template works

## What is in this repo

| Path | Purpose |
|---|---|
| `README.md` | Deploy button and customer guide |
| `infra/main.bicep` | The template source |
| `infra/azuredeploy.json` | The compiled template that the button opens |
| `infra/createUiDefinition.json` | The form in the Azure portal |
| `infra/site-access.ps1` | Optional: limits the app to one SharePoint site (`Check`, `Grant`, `Undo`) |
| `infra/bicepconfig.json` | Turns on Microsoft Graph in the template |
| `infra/release.json` | Repo name and version |
| `src/` | The Azure Functions code (Python 3.11) |
| `tests/` | Automated tests |
| `.github/workflows/release.yml` | Builds and publishes `app.zip` when a version tag is pushed |
| `docs/` | This guide, the SPFx handover and the test report |

## Form fields

| Field | Default | Note |
|---|---|---|
| Region | Resource group's region | Decides which AI models are offered |
| SharePoint site address | None | The only SharePoint value needed |
| Short name | `procintel` | Used in every resource name |
| AI model | `gpt-5-mini` | The tested model |
| AI capacity | 100 | Thousand tokens per minute; a limit, not a price |
| Hourly scan | Off | On: also processes every existing document |

## What Azure creates

| Resource | Purpose |
|---|---|
| Function App (Flex Consumption) | Runs the code |
| Storage account | Holds the code package and timer state; no access keys |
| Azure OpenAI with one model | Reads documents and conversations; no API keys |
| Application Insights and Log Analytics | Logs, kept 30 days |
| Role assignments and one small custom role | Let the app use its own storage, AI, logs and function key |
| Microsoft Graph permission `Sites.ReadWrite.All` | Lets the app read and write SharePoint |

## Functions

| Function | Trigger | Purpose |
|---|---|---|
| `process_library_trigger` | `POST /api/process_library` | Documents into steps |
| `feedback_steps_trigger` | `POST /api/feedback_steps` | Conversation summary |
| `suggest_resolution_trigger` | `POST /api/suggest_resolution` | Suggested procedure change |
| `setup_check` | `GET /api/setup/check` | What is ready and what is missing |
| `process_library_hourly` | Every hour | Library scan, only if switched on |
| `finish_setup_timer` | Every 5 minutes | Tests SharePoint, lists and AI, then writes App Configuration; writes again if the key changes |

## Security
- No passwords or secrets in the form, the repo or the app settings. The app signs in with its own Azure identity.
- `Sites.ReadWrite.All` covers every site in the tenant, although the code uses only one. A customer who does not accept
  that can run `infra/site-access.ps1 -Mode Grant` afterwards: it switches the app to `Sites.Selected` for one site.
- The app has no email permission, because no function reads or sends email.
- The function key is stored in App Configuration, because the SharePoint app reads it there. Limit who can read that list.

## Why a Global Administrator must deploy
The template grants a Microsoft Entra permission. Entra ID accepts that only from a Global Administrator (or Privileged Role
Administrator) in the Azure portal. For anyone else the deployment ends as **Failed** at `sharePointAccess`.
Starting the deployment from SPFx code does not work either, even for a Global Administrator. SPFx must open the portal URL.

## Publishing a version
1. Change `tag` in `infra/release.json` (and `repo` if the repo moves), and the links in `README.md`.
2. Run `az bicep build --file infra/main.bicep --outfile infra/azuredeploy.json`.
3. Commit, push, then push a tag with the same name, for example `v1.0.1`.
4. Wait until the **release** workflow is green and `app.zip` is attached to the release.
5. Only then share the link. The repo must be public, or the button cannot read the files.
