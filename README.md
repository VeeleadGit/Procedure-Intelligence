# Procedure Intelligence: one-click Azure setup

Installs the Procedure Intelligence backend in your own Azure subscription and connects it to your SharePoint site.

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2Fazuredeploy.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2FVeeleadGit%2FProcedure-Intelligence%2Fv1.1.0%2Finfra%2FcreateUiDefinition.json)

## Before you click
- Sign in as a **Global Administrator** who is also **Owner** of a paid Azure subscription in the same Microsoft 365 tenant.
  With any other account the deployment fails at the SharePoint permission. Free trials have no AI quota.
- The Procedure Intelligence app already set up on your SharePoint site. The site must have the `Procedures` library and the
  lists `ProcedureSteps`, `ReviewerConversations`, `ProcedureFeedback` and `AppConfiguration`, with all their columns.

## Step 1: Deploy (about 10 minutes)
1. Click **Deploy to Azure** and sign in. If asked "Do you trust the authors' code?", choose **Yes**; otherwise the model list stays empty.
2. Create a **new resource group** and pick a region.
3. Enter your SharePoint site address, for example `https://contoso.sharepoint.com/sites/Procedures`.
4. Check the AI settings, then **Review + create** and **Create**.

## Step 2: Nothing to run
The app tests its SharePoint access, the lists and the AI model. Usually within about 15 minutes it fills in your site's **App Configuration** list by itself:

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
| Deployment failed at `sharePointAccess` or "Authorization_RequestDenied" | The account is not a Global Administrator, or the role is not activated. Sign in as one and click **Redeploy** |
| "Permission is not active yet" | Wait. Microsoft can take a while to apply a new permission |
| Missing list or column | Run the setup in the SharePoint app, then wait 5 minutes |
| A failed "Failure Anomalies" deployment | Harmless. To avoid it, run `az provider register --namespace Microsoft.AlertsManagement` |

## Good to know
- The function key is stored in the App Configuration list, so limit who can read that list.
- If two installs point to the same site, the newest one is used.
- **Update:** deploy a newer version to the same resource group with the same short name.
- **SharePoint access:** the app gets `Sites.ReadWrite.All`, which technically covers every site in the tenant. The code uses
  only the site you enter. To limit it to that one site, a Global Administrator can run
  [site-access.ps1](infra/site-access.ps1) with `-Mode Grant`. This is optional.
- **Uninstall:** delete the resource group; the permission goes with it. To install again, use a new resource
  group name, because Azure keeps the deleted AI account's name for 48 hours.
