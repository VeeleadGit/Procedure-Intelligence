# Procedure Intelligence: add the Azure setup button with a coding agent

For the SPFx team. Version `v1.2.0`, 31 December 2026.

You give the prompt in section 5 to your coding agent. The agent adds the **Azure setup** button to the web part. A customer's
Global Administrator then clicks that button, and the backend is installed in their Azure and connected to their site.

> **Status: use a test site only for now.** The setup page passed its simulated tests and its read-only checks against real Azure
> and SharePoint. One full install with a real sign-in is still missing. Do not give the button to customers before that has
> passed (section 6).

## 1. Links

| What | Link |
|---|---|
| Setup page the button opens | `https://veeleadgit.github.io/Procedure-Intelligence/installer/` |
| Button guide, with the code | [SPFX-ONE-CLICK-SETUP.md](https://github.com/VeeleadGit/Procedure-Intelligence/blob/v1.2.0/docs/SPFX-ONE-CLICK-SETUP.md) |
| Lists, columns, API requests and responses | [SPFX-DEPLOY-HANDOVER.md](https://github.com/VeeleadGit/Procedure-Intelligence/blob/v1.2.0/docs/SPFX-DEPLOY-HANDOVER.md) |
| What has been tested | [TEST-REPORT.md](https://github.com/VeeleadGit/Procedure-Intelligence/blob/v1.2.0/docs/TEST-REPORT.md) |

**Do not open the setup page link by itself.** It needs the site address and tenant ID, which the button adds:

```text
https://veeleadgit.github.io/Procedure-Intelligence/installer/?site=<site address>&tenant=<tenant ID>
```

Example, with both values URL-encoded:

```text
https://veeleadgit.github.io/Procedure-Intelligence/installer/?site=https%3A%2F%2Fcontoso.sharepoint.com%2Fsites%2FProcedures&tenant=00000000-0000-0000-0000-000000000000
```

## 2. Who does what

| Who | Does |
|---|---|
| Your agent | Adds the button, the connection status and the reading of the settings. Builds and checks the code |
| Your developer | Reviews the change, deploys the package to a test site |
| A Global Administrator | Clicks the button, signs in and clicks **Install**. **An agent must not do this step** |
| Setup page | Creates the Azure resources, gives the app access to this one site, installs and tests the app |
| Backend | Saves its address and key in the site's App Configuration list |

## 3. What the administrator sees

1. In the web part: **Not connected**, and the **Azure setup** button.
2. After the click, a pop-up with **our setup page**. This is not the Azure portal.
3. **Sign in with Microsoft.** The first time, Microsoft asks them to approve "Contract AI Installer".
4. A short form:

   | Field | What to choose |
   |---|---|
   | Azure subscription | A paid subscription of which they are Owner |
   | Region | East US 2 is chosen already when it is available |
   | AI model | Only models with free quota are shown. The recommended one is first |
   | Short name | 3 to 12 lowercase letters or digits. The resource group becomes `rg-<short name>` |

5. **Install**, then five steps on the screen. This should take 15 to 20 minutes. The window must stay open.
6. **Connected.** The web part reads the list again and also shows **Connected**. Nobody copies a URL or key.

## 4. Before you start

- [ ] The agent can open and build your SPFx project.
- [ ] The agent can open the links in section 1. If not, download the three documents and add them to the project.
- [ ] You have a **test site** whose address looks like `https://name.sharepoint.com/sites/…` or `/teams/…`. The root site and subsites do not work.
- [ ] For the test: someone who is Global Administrator **and** Owner of a paid Azure subscription. Free trials have no AI quota.

## 5. The prompt for your agent

Open the SPFx project in your agent, then copy everything in this block.

````text
Add an "Azure setup" button to this SPFx project (Procedure Intelligence). It opens an existing setup page that installs our
Azure backend. The backend then saves its address and key in a SharePoint list, and this web part reads them from there.
You are building only the SPFx side. The setup page and the backend already exist.

READ FIRST, COMPLETELY
1. https://raw.githubusercontent.com/VeeleadGit/Procedure-Intelligence/v1.2.0/docs/SPFX-ONE-CLICK-SETUP.md
   The button code, the screen states and the rules.
2. https://raw.githubusercontent.com/VeeleadGit/Procedure-Intelligence/v1.2.0/docs/SPFX-DEPLOY-HANDOVER.md
   Lists, columns, rows, API requests, responses and errors.
3. https://raw.githubusercontent.com/VeeleadGit/Procedure-Intelligence/v1.2.0/docs/TEST-REPORT.md
   What has not been tested yet.
If you cannot open them, look for the same file names in this project. If they are not there, stop and ask me for them.
Do not guess what they say.

STEP 1: CHECK ONLY, CHANGE NOTHING
Find and report, with file names and line numbers:
- The SPFx, React and TypeScript versions, and the build command.
- Any existing Azure setup button, portal.azure.com link, azuredeploy.json link, or direct calls to Azure or
  management.azure.com.
- Every place that reads or writes the App Configuration list, and the rows "plantAi", "AIExtract", "azureSetup" and "aiSetup".
- Every place that calls the backend, and where the URL and key come from. Report any key written in the code, without
  showing its value.
- The code that creates the library, lists and columns. Compare every address, column name and column type with section 3 of
  document 2, and list each difference.
- How PI_CaseId is created, and whether two cases can get the same value.
Then show me a short plan: the files you will change and why. Wait for my "yes" before you change anything.

STEP 2: BUILD
1. Add azureSetup.ts with the code from document 1. Adapt only what this project needs, and tell me what you adapted.
2. The button opens this page in a pop-up, directly in the click handler, with nothing awaited before it:
   https://veeleadgit.github.io/Procedure-Intelligence/installer/?site=<web.absoluteUrl>&tenant=<aadInfo.tenantId>
   Encode both values. Take them from the page context. Never write a site address or tenant ID in the code.
3. If the pop-up is blocked, show: "Allow pop-ups for this site, then click Azure setup again."
4. Accept a message from the pop-up only if its origin is exactly https://veeleadgit.github.io and its type is
   "installer-result". The message is only a signal to read the list again. It holds no URL or key.
5. Read the rows "azureSetup" and "plantAi" from Lists/AppConfiguration: when the web part loads, after that message, and
   when the user clicks "Check again". The row name is in PI_ConfigKey and the JSON is in PI_ConfigValue.
6. Show these states:
   - azureSetup.stage is "done", and plantAi has functionUrl and functionKey: "Connected", with templateVersion.
   - No azureSetup row, but plantAi has functionUrl and functionKey: "Connected (set up by hand)".
   - The list cannot be read: "You do not have access to the settings. Ask your site administrator."
   - Anything else: "Not connected", with the Azure setup button.
7. Show the button only to site administrators, with this note: "Sign in as a Global Administrator who is Owner of a paid
   Azure subscription." On a connected site, ask for confirmation first, because a new install replaces the connection.
8. Backend calls use the URL and key from the list, with the header x-functions-key. On error 401, read the list again and
   try once more, then show "Connection expired."
9. Remove the old portal.azure.com button and any direct Azure calls that belonged to it. Show me anything you are unsure about
   instead of removing it.
10. Correct the list and column differences from step 1 that I approved. Do not delete or rename existing columns or data.

RULES
- Do not create anything in Azure from SPFx. Do not add webApiPermissionRequests for this feature.
- Never put the key in the code, the package, the browser storage, logs, error messages or your answers to me.
- When saving other settings in "plantAi" or "AIExtract", read the row, change only your value and save the whole JSON.
- Do not create, change or delete the rows "azureSetup" and "azureInstall". Ignore "azureInstall". Leave "aiSetup" as it is and
  tell me what uses it.
- Do not sign in to the setup page, click Install, approve permissions, or ask me for a password or code. A person does this.
- Do not deploy the package or change a live site without my "yes".
- Follow the style and components this project already uses. Change nothing that is not needed for this task.

STEP 3: CHECK YOUR WORK
- Run the project's own build, lint and tests. Show the real result, including failures.
- Test each state in item 6 with sample rows. Also test a row with damaged JSON, a blocked pop-up, and a message from a wrong
  origin (it must be ignored).
- Search the changed files and the built package for "portal.azure.com", "management.azure.com" and written-in keys.
- Never say something works if you did not run it. Say "not tested" instead.

STEP 4: REPORT
- Files changed, with one line for each.
- A table: check, result (Pass / Fail / Not tested), evidence.
- Remaining differences in lists and columns.
- What a person must do next: deploy to a test site, then follow section 6 of document 1 with a Global Administrator.
````

## 6. Test it with a real administrator

Do this on the test site after your developer has reviewed and deployed the package.

- [ ] Before setup, the web part shows **Not connected**.
- [ ] The button opens the setup page, with the right site address at the top.
- [ ] The administrator signs in, fills in the form and clicks **Install**.
- [ ] All five steps show **Done**, and the page shows **Connected**.
- [ ] The web part shows **Connected** and `v1.2.0` without a page refresh.
- [ ] In App Configuration, `plantAi` and `AIExtract` have a `functionUrl` and `functionKey`, and their other values did not change.
- [ ] A case summary loads.
- [ ] One `.docx` and one `.pdf` document in the Procedures library become unapproved steps.
- [ ] A user who is not a site administrator does not see the button.

This creates real Azure resources, which the chosen subscription pays for. Avoid many repeated test installs: Microsoft may block
new Azure OpenAI resources for some hours. To remove a test install, delete its resource group `rg-<short name>`. The web part
keeps showing the old connection until you install again.

## 7. If something goes wrong

| Message or problem | What to do |
|---|---|
| "Open this page with the Azure setup button…" | The site address or tenant ID is missing or wrong in the link |
| The pop-up does not open | Allow pop-ups for the SharePoint site |
| "The browser blocked the sign-in window" | Allow pop-ups for `veeleadgit.github.io` too |
| "Only a Global Administrator can run this setup" | Use another account, or activate the role first, then sign in again |
| "Your organisation has not approved…" | A Global Administrator must accept the request in the sign-in window |
| "You must be Owner of the chosen Azure subscription" | Choose another subscription, or ask for the Owner role |
| "This site is missing: …" | Create the named lists or columns, then try again |
| No AI model is shown, or "not enough AI model quota" | Choose another region or model |
| "unusual activity" | Microsoft is blocking new Azure OpenAI resources. Try the next day, use another subscription, or open an Azure support request |
| "This short name was used before" | Choose another short name |
| The window was closed too early | Click **Azure setup** again, then **Continue that install** |
| "Everything is installed, but the app is not ready yet" | Wait 10 minutes, click **Azure setup** again, then **Continue that install** |
| `Authorization_RequestDenied` in the Azure portal | The old v1.1.0 button is still in use. Replace it |

## 8. Know this before customers use it

**Anyone who can read the App Configuration list can read the key and call the backend.** Limit who can read that list. People who
use the web part's AI functions need that access, because the web part reads the key as the signed-in user.

## 9. Please send back

- The agent's report from step 4.
- The result of the checklist in section 6.
- If it failed: the exact message, the step that stopped, and a screenshot. **Never send the key.**
