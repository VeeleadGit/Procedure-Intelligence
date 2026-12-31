# Test report, v1.2.0

31 December 2026. **Not ready for customers yet:** one full install through the published setup page is still missing.

## Why v1.2.0 exists
In v1.1.0 the template asked for the SharePoint permission itself. That worked from the Azure command line, but Microsoft
refused it from the Azure portal (`Authorization_RequestDenied`), even for a Global Administrator. v1.2.0 replaces the portal
button with our own setup page.

## Tested against real Azure and SharePoint, read only
Every change was stopped before it left the PC.

| Test | Result |
|---|---|
| Global Administrator check, site, lists and columns | Pass |
| Subscriptions, regions, models with free quota | Pass |
| Owner check, Azure services switched on | Pass |
| No error from any read | Pass |

## Tested with a simulated Azure and SharePoint
The real page in Microsoft Edge, 46 checks.

| Area | Result |
|---|---|
| Full install ends Connected; access is given before the code is installed | Pass |
| Access is `write` on one site only; the old all-sites permission is removed | Pass |
| Running it twice duplicates nothing; a closed window can be continued | Pass |
| Refused without any change: not an administrator, wrong organisation, no consent, no subscription, not Owner, missing list or column, changed address | Pass |
| Clear message: pop-up blocked, no quota, Azure failure, app not ready, another install on the site | Pass |
| No access for an install that is not ours: other template, code, site, app, identity or address | Pass |
| No key in the page or in the message to SPFx; refuses to run inside another page | Pass |

Backend: 14 automated tests pass, including opening a document by its library address with the new one-site access.

## Not tested yet
- A full install through the published page, with a real sign-in
- The app working with one-site access (`Sites.Selected`), including `.docx` and `.pdf` documents
- The SPFx web part opening the page and showing Connected
- An install in another company's tenant

## Seen during testing
For some hours on 31 December 2026 Microsoft refused new Azure OpenAI resources in our test subscription as "unusual
activity", in all four regions tried. Many test installs had been made the day before. It cleared without a change on our side,
and Azure then accepted the template for both passes (`az deployment group validate`). The page shows a clear message for this.
