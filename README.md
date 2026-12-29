# Procedure Intelligence: one-click Azure setup

Installs the Procedure Intelligence backend in your own Azure subscription and connects it to your SharePoint site.

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2FPrethish-veelead%2Fprocedure-intelligence-azure%2Fv1.0.0%2Finfra%2Fazuredeploy.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2FPrethish-veelead%2Fprocedure-intelligence-azure%2Fv1.0.0%2Finfra%2FcreateUiDefinition.json)

## Before you click
- A paid Azure subscription where you are **Owner**. Free trials have no AI quota.
- A **Global Administrator** of the same Microsoft 365 tenant, for step 2.
- The Procedure Intelligence app already set up on your SharePoint site. The site must have the `Procedures` library and the
  lists `ProcedureSteps`, `ReviewerConversations`, `ProcedureFeedback` and `AppConfiguration`.

## Step 1: Deploy (about 10 minutes)
1. Click **Deploy to Azure** and sign in. If asked "Do you trust the authors' code?", choose **Yes**; otherwise the model list stays empty.
2. Create a **new resource group** and pick a region.
3. Enter your SharePoint site address, for example `https://contoso.sharepoint.com/sites/Procedures`.
4. Check the AI settings, then **Review + create** and **Create**.

## Step 2: Allow access to your site (once, Global Administrator)
Azure cannot grant SharePoint access from the button. When the deployment is complete, open **Outputs**, copy
`step1_accessCommand`, run it in **Windows PowerShell** on your PC, sign in, and type `YES`.
It gives the new app access to **this one site only**. The first time, you may need
`Install-Module Microsoft.Graph.Authentication -Scope CurrentUser`.

## Step 3: Nothing to do
Within about 15 minutes the app fills in your site's **App Configuration** list by itself:

| Row | What is filled in |
|---|---|
| `plantAi` | `functionUrl`, `functionKey` |
| `AIExtract` | `functionUrl`, `functionKey` |
| `azureSetup` | `stage: done`, app name, version, install time |

Other values in those rows are kept. When `azureSetup` appears, refresh the SharePoint app.

## If something is missing
Call the `setupCheckUrl` output with the function key (Azure portal > your function app > **App keys** > `default`) in an
`x-functions-key` header. It lists each check in plain words.

| Problem | Fix |
|---|---|
| Quota error | Lower the AI capacity or choose another region |
| Code install (`onedeploy`) failed | Permissions were still spreading: click **Redeploy** |
| "Permission is not active yet" | Run step 2, wait 10 minutes |
| Missing list or column | Run the setup in the SharePoint app, then wait 5 minutes |
| A failed "Failure Anomalies" deployment | Harmless. To avoid it, run `az provider register --namespace Microsoft.AlertsManagement` |

## Good to know
- The function key is stored in the App Configuration list, so limit who can read that list.
- If two installs point to the same site, the newest one is used.
- **Update:** deploy a newer version to the same resource group with the same short name.
- **Uninstall:** run the step 2 command with `-Mode Undo`, then delete the resource group. To install again, use a new resource
  group name, because Azure keeps the deleted AI account's name for 48 hours.
