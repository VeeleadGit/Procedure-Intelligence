# Procedure Intelligence: the Azure setup button in SPFx

For the SPFx team. Version `v1.2.0`. For the API requests and responses, see the [full handover](SPFX-DEPLOY-HANDOVER.md).

**Replace the old button.** The `portal.azure.com` link of v1.1.0 fails with `Authorization_RequestDenied`, because Microsoft
does not let a template opened in the Azure portal grant a SharePoint permission. The new button opens our own setup page.

## 1. How it works

```text
SPFx button ──opens──> Setup page ──installs──> Backend in the customer's Azure
                                                     │ writes its address and key
                                                     ▼
SPFx <───────────────reads─────────────── App Configuration list
```

1. The site administrator clicks **Azure setup**. SPFx opens the setup page in a pop-up and passes the site address and tenant ID.
2. The admin signs in. The first time, Microsoft asks them to accept "Contract AI Installer".
3. The admin chooses subscription, region, AI model and short name, and clicks **Install**.
4. After about 15 to 20 minutes the page shows **Connected** and tells SPFx, which reads the list again.

The admin must be Global Administrator and Owner of a paid Azure subscription. SPFx needs no Azure permissions in its package.

## 2. Code

`azureSetup.ts`:

```typescript
const SETUP_ORIGIN = 'https://veeleadgit.github.io';
const SETUP_PAGE = `${SETUP_ORIGIN}/Procedure-Intelligence/installer/`;

/** Opens the setup page. Returns false when the browser blocked the pop-up. */
export function openAzureSetup(siteUrl: string, tenantId: string, onFinished: () => void): boolean {
  const popup = window.open(
    `${SETUP_PAGE}?site=${encodeURIComponent(siteUrl)}&tenant=${encodeURIComponent(tenantId)}`, 'azureSetup', 'width=760,height=900');
  if (!popup) return false;
  const listener = (e: MessageEvent): void => {
    if (e.origin !== SETUP_ORIGIN || !e.data || e.data.type !== 'installer-result') return;
    window.removeEventListener('message', listener);
    onFinished();   // read the list again; the message itself holds no connection values
  };
  window.addEventListener('message', listener);
  return true;
}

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
  // No azureSetup row: connected by hand before this setup existed.
  return { status: 'manual', apiBaseUrl: plantAi.functionUrl.replace(/\/feedback_steps\/?$/, ''), functionKey: plantAi.functionKey };
}
```

In the web part:

```typescript
import { SPHttpClient } from '@microsoft/sp-http';
import { openAzureSetup, readConnection } from './azureSetup';

const { web, aadInfo } = this.context.pageContext;

// When the screen loads, on "Check again", and when the setup page has finished
const refresh = async (): Promise<void> => {
  const connection = await readConnection(web.absoluteUrl, web.serverRelativeUrl, async url => {
    const response = await this.context.spHttpClient.get(url, SPHttpClient.configurations.v1);
    if (!response.ok) throw new Error(`App Configuration could not be read (${response.status}).`);
    return response.json();
  });
  this.showConnection(connection);
};

// "Azure setup": call this directly in the click handler, or the browser blocks the pop-up
if (!openAzureSetup(web.absoluteUrl, aadInfo.tenantId.toString(), refresh)) {
  this.showMessage('Allow pop-ups for this site, then click Azure setup again.');
}
```

## 3. What the screen shows

| What is in the list | Show |
|---|---|
| `azureSetup.stage` is `done`, and `plantAi` has a URL and key | **Connected**, with the version |
| No `azureSetup`, but `plantAi` has a URL and key | **Connected (set up by hand)** |
| Anything else | **Not connected**, and the **Azure setup** button |
| The list cannot be read | "You do not have access to the settings. Ask your site administrator." |

- Show the button to site administrators only, with this note: "Sign in as a Global Administrator who is Owner of a paid Azure subscription."
- Add **Check again**, in case the pop-up was closed.
- On a connected site, ask for confirmation first: a new install replaces the connection.
- `azureInstall` is the setup page's own row. It lets the admin continue an install after closing the window. Ignore it.

## 4. Before the button is clicked

SPFx must have created the library, lists and columns in the [full handover, section 3](SPFX-DEPLOY-HANDOVER.md#3-names-that-must-exist).
The setup page checks them first and names anything missing, before it creates anything in Azure.
The `AIProcessed` column is no longer needed from SPFx: the setup page adds it.

The site address must look like `https://name.sharepoint.com/sites/…` or `/teams/…`. The root site and subsites are not supported.

## 5. Rules

- Do not put the key in the package, in logs or in error messages. Read it from the list each time the web part loads.
- Anyone who can read App Configuration can call the backend. Limit who can read that list.
- Saving other settings in `plantAi` or `AIExtract`? Read the row, change your value and save the whole JSON, so the URL and key are kept.
- If a call returns 401, read the list again and try once more. The key may have changed.

## 6. Test before release

Use a test site, never one in use.

- [ ] Before setup, the screen shows **Not connected**.
- [ ] The button opens the setup page with the right site address at the top.
- [ ] After the install, the web part shows **Connected** and `v1.2.0` without a page refresh.
- [ ] Closing the window during the install, then clicking **Azure setup** again, offers **Continue that install**.
- [ ] The other values in `plantAi` and `AIExtract` did not change.
- [ ] A case summary loads, and a `.docx` and a `.pdf` document become steps.
- [ ] A user who is not a site administrator does not see the button.
