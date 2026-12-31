# Procedure Intelligence: Azure setup

Installs the Procedure Intelligence backend in your own Azure subscription and connects it to one SharePoint site.

**Do not use the "Deploy to Azure" button from v1.1.0 or earlier.** Microsoft refuses its SharePoint permission
(`Authorization_RequestDenied`), even for a Global Administrator.

## Before you start
- An account that is **Global Administrator** and **Owner** of a paid Azure subscription, in the same Microsoft 365
  organisation as the SharePoint site. Free trials have no AI quota.
- The Procedure Intelligence app already set up on the SharePoint site, with its library and lists.

## Install (about 15 to 20 minutes)
1. On the SharePoint site, open Procedure Intelligence and click **Azure setup**. A setup window opens.
2. Click **Sign in with Microsoft**. The first time, accept "Contract AI Installer" for your organisation.
3. Choose the subscription, region, AI model and a short name. Click **Install**.
4. Keep the window open until it shows **Connected**. There is no command to run.

If the window closes, click **Azure setup** again and choose **Continue that install**.

## If it stops

| Message | What to do |
|---|---|
| Only a Global Administrator can run this setup | Sign in with another account, or activate the role first |
| Your organisation has not approved "Contract AI Installer" | A Global Administrator accepts it in the sign-in window |
| You must be Owner of the chosen Azure subscription | Ask for the Owner role, or choose another subscription |
| Not enough AI model quota | Choose another model or region |
| "Unusual activity" | Microsoft is blocking new AI resources in that subscription. Try the next day, use another subscription, or open an Azure support request |
| This site is missing: … | Finish the setup in the SharePoint app, then try again |
| Installed, but not ready yet | Wait 10 minutes, open **Azure setup** again and choose **Continue that install** |

## Good to know
- **Access:** the app can read and write only the SharePoint site you started from (`Sites.Selected`).
- **Key:** the app's key is stored in the site's App Configuration list, so limit who can read that list.
- **Update:** run **Azure setup** again with the same short name.
- **Uninstall:** delete the resource group in Azure, then the `azureSetup` and `azureInstall` rows in App Configuration.
  To install again within 48 hours, use a different short name.

For the SPFx team: [docs/SPFX-ONE-CLICK-SETUP.md](docs/SPFX-ONE-CLICK-SETUP.md).
