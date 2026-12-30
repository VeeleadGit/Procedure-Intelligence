# Procedure Intelligence: adding the one-click Azure setup to SPFx

For the SPFx team. Template version `v1.1.0`.

This document covers one thing: the **Azure setup** screen in the web part, which sends the customer to Azure and then
connects to the backend they installed. For the API requests and responses, see the
[full handover](https://github.com/VeeleadGit/Procedure-Intelligence/blob/main/docs/SPFX-DEPLOY-HANDOVER.md).

## 1. The one-click URL

Open this address from the **Azure setup** button:

```text
https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2Fazuredeploy.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2FcreateUiDefinition.json
```

- Use it exactly as written. The `%3A` and `%2F` codes are required, so do not decode or encode it again.
- It is the same for every customer and contains no secret.
- `v1.1.0` appears twice. For a new template version, change both.
- It cannot carry the SharePoint site address. The customer pastes that into the Azure form, so show it with a **Copy** button.

## 2. The idea

SPFx and Azure never talk to each other during setup. They share one SharePoint list, **App Configuration**:

```text
SPFx button ──opens──> Azure portal ──creates──> Backend (Function App)
                                                      │
                                                      │ writes its URLs and key
                                                      ▼
SPFx <──────────────reads────────────── App Configuration list
```

So SPFx does only two things: **open the URL**, and **read the list**. It needs no Azure sign-in, no Azure permissions in
the package, and never writes the connection values itself.

## 3. What happens, step by step

| # | Who | What |
|---|---|---|
| 1 | SPFx | Creates the library, lists and columns. Do this first: the backend waits until they all exist |
| 2 | Global Administrator | Copies the site address in SPFx and clicks **Azure setup** |
| 3 | Global Administrator | In Azure: picks a paid subscription they own, creates a resource group, picks region, short name and AI model, pastes the site address, clicks **Review + create**, then **Create** |
| 4 | Azure | Creates the resources in section 4, grants the SharePoint permission and installs the code. About 10 minutes |
| 5 | Backend | Every 5 minutes, tests its SharePoint access, the lists and the AI model. When all pass, it writes the App Configuration rows |
| 6 | SPFx | Reads the rows and shows **Connected** |

**Nothing has to be run by hand.** But the person in step 3 must be a Global Administrator, because the template grants a
SharePoint permission. With any other account the deployment fails. SPFx must open the URL; it cannot start the deployment
from code, because Microsoft then refuses the permission even for a Global Administrator.

**Action needed:** SPFx does not create the `AIProcessed` column (single line of text) in the `Procedures` library yet. Without
it the backend never fills in App Configuration. Add it with exactly that internal name.

## 4. What the template does in Azure

1. Creates a Function App (the backend), its hosting plan and storage.
2. Creates an Azure OpenAI account with the chosen model (`gpt-5-mini` by default).
3. Creates logging: Application Insights and Log Analytics.
4. Gives the backend its own Azure identity, so there is no password to store or renew.
5. Gives that identity SharePoint read and write permission (`Sites.ReadWrite.All`).
6. Allows browser calls only from the SharePoint host of the site address entered in the form.
7. Installs the backend code, `app.zip`, from the `v1.1.0` GitHub release.

Then, every 5 minutes, the backend:

1. Checks that it can open the site. If not, it stops and tries again next time.
2. Checks that the library, lists and columns exist. If any are missing, it stops and tries again next time.
3. Checks `azureSetup`. If a **newer** install already owns the site, it changes nothing.
4. For a new install, checks that the AI model answers. If not, it stops and tries again next time.
5. Writes `functionUrl` and `functionKey` into `plantAi` and `AIExtract`, and keeps all other values in those rows.
6. Writes `azureSetup` last. So when its `stage` is `done`, the other rows are ready.

## 5. The rows SPFx reads

List address: `Lists/AppConfiguration`. The row name is in `PI_ConfigKey`; the JSON is in `PI_ConfigValue`.

| Row | Read | Used for |
|---|---|---|
| `azureSetup` | `stage`, `apiBaseUrl`, `templateVersion` | Is the setup finished, and which version |
| `plantAi` | `functionUrl`, `functionKey` | Case summary (`/feedback_steps`) |
| `AIExtract` | `functionUrl`, `functionKey` | Turning documents into steps (`/process_library`) |

For `suggest_resolution`, call `{apiBaseUrl}/suggest_resolution` with the same key.

## 6. What the screen shows

| What is in the list | Show |
|---|---|
| `azureSetup.stage` is `done`, and `plantAi` has a URL and key | **Connected**, with the version |
| No `azureSetup`, but `plantAi` has a URL and key | **Connected (set up by hand)**. The original site is like this |
| Anything else | **Not connected**, with the steps and the **Azure setup** button |
| The list cannot be read | "You do not have access to the settings. Ask your site administrator." |

Controls on the screen, shown to site administrators only:

1. The site address with a **Copy** button.
2. **Azure setup**, which opens the URL in a new tab.
3. A reminder: "Sign in to Azure as a Global Administrator who is Owner of a paid subscription."
4. **Check again**, which reads the list again.

Running the setup again on a connected site replaces its connection. Ask for confirmation before opening the URL.

## 7. Code to start from

`azureSetup.ts` has no dependencies. Pass it a function that does the GET request.

```typescript
export const AZURE_SETUP_URL =
  'https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2Fazuredeploy.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2FcreateUiDefinition.json';

export interface IConnection {
  status: 'connected' | 'manual' | 'notConnected';
  apiBaseUrl?: string;
  functionKey?: string;
  version?: string;
}

type GetJson = (url: string) => Promise<{ value: { PI_ConfigKey: string; PI_ConfigValue: string }[] }>;

function parse(text: string | undefined): any {
  try { return JSON.parse(text || '{}') || {}; } catch { return {}; }
}

export async function readConnection(webUrl: string, webPath: string, getJson: GetJson): Promise<IConnection> {
  const list = encodeURIComponent(`${webPath}/Lists/AppConfiguration`.replace(/'/g, "''"));
  const filter = encodeURIComponent("PI_ConfigKey eq 'azureSetup' or PI_ConfigKey eq 'plantAi'");
  const data = await getJson(
    `${webUrl}/_api/web/GetList('${list}')/items?$select=PI_ConfigKey,PI_ConfigValue&$filter=${filter}`);

  const row = (key: string): any => parse(data.value.filter(r => r.PI_ConfigKey === key)[0]?.PI_ConfigValue);
  const setup = row('azureSetup');
  const plantAi = row('plantAi');

  if (!plantAi.functionUrl || !plantAi.functionKey) return { status: 'notConnected' };
  if (setup.stage === 'done') {
    return { status: 'connected', apiBaseUrl: setup.apiBaseUrl, functionKey: plantAi.functionKey, version: setup.templateVersion };
  }
  // No azureSetup row: connected by hand before this template existed.
  return { status: 'manual', apiBaseUrl: plantAi.functionUrl.replace(/\/feedback_steps\/?$/, ''), functionKey: plantAi.functionKey };
}
```

In the web part:

```typescript
import { SPHttpClient } from '@microsoft/sp-http';
import { AZURE_SETUP_URL, readConnection } from './azureSetup';

const web = this.context.pageContext.web;

// Loading the screen, and "Check again"
const connection = await readConnection(web.absoluteUrl, web.serverRelativeUrl, async url => {
  const response = await this.context.spHttpClient.get(url, SPHttpClient.configurations.v1);
  if (!response.ok) throw new Error(`App Configuration could not be read (${response.status}).`);
  return response.json();
});

// "Copy": the address the customer pastes into the Azure form
await navigator.clipboard.writeText(web.absoluteUrl);

// "Azure setup"
window.open(AZURE_SETUP_URL, '_blank', 'noopener');
```

Calling the backend afterwards:

```typescript
const response = await fetch(`${connection.apiBaseUrl}/feedback_steps`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'x-functions-key': connection.functionKey! },
  body: JSON.stringify({ feedbackId: 'FC-0010' })
});
```

## 8. Rules to follow

- **Do not put the key in the package, in logs or in error messages.** Read it from the list each time the web part loads.
- Anyone who can read App Configuration can call the backend. Limit who can read that list. Users who call the backend from
  the web part do need read access.
- Saving other settings in `plantAi` or `AIExtract`? Read the row, change your value and save the whole JSON, so the
  URL and key are not lost.
- If a call returns 401, read the list again and try once more. The key may have changed.

## 9. If it stays on "Not connected"

| Cause | Fix |
|---|---|
| The deployment failed at `sharePointAccess` | Deploy as a Global Administrator |
| The deployment finished less than 15 minutes ago | Wait. Microsoft can take a while to apply a new permission |
| A list or column is missing | Create it with the exact name (full handover, section 3) |
| The wrong site address was entered in Azure | Deploy again with the right address |
| Azure says there is no AI quota | Use a paid subscription, lower the AI capacity or pick another region |
| Azure says "unusual activity" | Try later. If it repeats, open an Azure support request with the tracking ID |

To see the exact reason, call `GET {setupCheckUrl}` with the header `x-functions-key`. The URL is on the deployment's
**Outputs** page, and the key is in the Function App under **App keys > default**. The answer lists each check in plain words.

## 10. Test before release

Use a **test site**, never a site in use, because the setup replaces the site's current connection.

- [ ] On a site newly created by SPFx, the `Procedures` library has the `AIProcessed` column.
- [ ] Before setup, the screen shows **Not connected**.
- [ ] The button opens the Azure form with no error, and the copied site address is accepted.
- [ ] After the deployment, with nothing else run, **Check again** shows **Connected** and `v1.1.0`.
- [ ] `plantAi` and `AIExtract` have the new URL and key, and their other values did not change.
- [ ] A case summary loads from the web part.
- [ ] A user who is not a site administrator does not see the setup button.

Please send back the result of this list, and any row or column name that differs in your app.
