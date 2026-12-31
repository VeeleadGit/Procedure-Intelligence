import base64
import time
import requests
from typing import Dict, Any, List, Optional
from urllib.parse import quote, unquote, urlparse
from core.config import (
    AZURE_TENANT_ID,
    AZURE_CLIENT_ID,
    AZURE_CLIENT_SECRET,
    PROCEDURES_LIBRARY,
    PROCEDURE_STEPS_LIST,
    SHAREPOINT_SITE_URL,
)
from core.identity import managed_identity_token

class GraphService:
    def __init__(self):
        self.tenant_id = AZURE_TENANT_ID
        self.client_id = AZURE_CLIENT_ID
        self.client_secret = AZURE_CLIENT_SECRET
        self._site_id: Optional[str] = None
        self._list_ids: Optional[Dict[str, str]] = None
        self._drive_id: Optional[str] = None
        self._token: Optional[str] = None
        self._token_expires_at: float = 0

    @property
    def site_id(self) -> str:
        """Graph ID of the customer's site, resolved once from its address."""
        if not self._site_id:
            u = urlparse(SHAREPOINT_SITE_URL)
            address = f"{u.netloc}:{u.path}" if u.path else u.netloc
            resp = requests.get(f"https://graph.microsoft.com/v1.0/sites/{address}?$select=id", headers=self._headers(), timeout=30)
            resp.raise_for_status()
            self._site_id = resp.json()["id"]
        return self._site_id

    def list_id(self, path: str) -> str:
        """ID of a list or library from its fixed address inside the site, e.g. 'Lists/ProcedureSteps'."""
        if self._list_ids is None:
            url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists?$select=id,webUrl&$top=200"
            ids = {}
            while url:
                resp = requests.get(url, headers=self._headers(), timeout=30)
                resp.raise_for_status()
                data = resp.json()
                for item in data.get("value", []):
                    ids[unquote(item["webUrl"]).lower()] = item["id"]
                url = data.get("@odata.nextLink")
            self._list_ids = ids
        found = self._list_ids.get(f"{unquote(SHAREPOINT_SITE_URL)}/{path}".lower())
        if not found:
            raise LookupError(f"'{path}' was not found on the SharePoint site.")
        return found

    @property
    def library_id(self) -> str:
        """Drive ID of the Procedures library, resolved once from its list GUID."""
        if not self._drive_id:
            url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{self.list_id(PROCEDURES_LIBRARY)}/drive?$select=id"
            resp = requests.get(url, headers=self._headers(), timeout=30)
            resp.raise_for_status()
            self._drive_id = resp.json()["id"]
        return self._drive_id

    def get_token(self) -> str:
        if not self.client_secret:
            return managed_identity_token("https://graph.microsoft.com")
        if self._token and time.time() < self._token_expires_at - 60:
            return self._token

        url = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        payload = {
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "scope": "https://graph.microsoft.com/.default",
        }
        resp = requests.post(url, data=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        self._token_expires_at = time.time() + data.get("expires_in", 3600)
        return self._token

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.get_token()}",
            "Content-Type": "application/json",
        }

    def list_folders(self) -> List[Dict[str, Any]]:
        """List all top-level model folders in the Procedures library."""
        url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/root/children"
        resp = requests.get(url, headers=self._headers(), timeout=30)
        resp.raise_for_status()
        items = resp.json().get("value", [])
        return [item for item in items if "folder" in item]

    def list_files_in_folder(self, folder_id: str) -> List[Dict[str, Any]]:
        """List all files inside a model folder."""
        url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{folder_id}/children"
        resp = requests.get(url, headers=self._headers(), timeout=30)
        resp.raise_for_status()
        items = resp.json().get("value", [])
        return [item for item in items if "folder" not in item]

    def get_list_items(self, list_id: str) -> List[Dict[str, Any]]:
        """Read all items (fields only) of a SharePoint list, following paging."""
        url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{list_id}/items?expand=fields&$top=999"
        items = []
        while url:
            resp = requests.get(url, headers=self._headers(), timeout=60)
            resp.raise_for_status()
            data = resp.json()
            items.extend(item["fields"] for item in data.get("value", []))
            url = data.get("@odata.nextLink")
        return items

    def get_file_by_url(self, document_url: str) -> Dict[str, Any]:
        """Resolve a SharePoint document URL (direct path, Doc.aspx or sharing link) to a file in the Procedures library."""
        address = unquote(document_url.strip().split("?")[0])
        library = f"{unquote(SHAREPOINT_SITE_URL)}/{unquote(PROCEDURES_LIBRARY)}/"
        if address.lower().startswith(library.lower()):
            url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/root:/{quote(address[len(library):])}?$select=id,name,file,parentReference"
        else:
            encoded = "u!" + base64.urlsafe_b64encode(document_url.strip().encode()).decode().rstrip("=")
            url = f"https://graph.microsoft.com/v1.0/shares/{encoded}/driveItem?$select=id,name,file,parentReference"
        resp = requests.get(url, headers=self._headers(), timeout=30)
        if resp.status_code in (400, 403, 404):
            raise ValueError("Document not found or not accessible.")
        resp.raise_for_status()
        item = resp.json()
        if item.get("parentReference", {}).get("driveId") != self.library_id or "file" not in item:
            raise ValueError("The URL must point to a file inside the Procedures library.")
        return item

    def get_file_metadata(self, item_id: str) -> Dict[str, Any]:
        """Fetch list item fields for a file to check AIProcessed status."""
        url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{item_id}/listItem?expand=fields"
        resp = requests.get(url, headers=self._headers(), timeout=30)
        resp.raise_for_status()
        return resp.json().get("fields", {})

    def download_file_bytes(self, item_id: str) -> bytes:
        """Download raw file content bytes."""
        url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{item_id}/content"
        resp = requests.get(url, headers={"Authorization": f"Bearer {self.get_token()}"}, timeout=60)
        resp.raise_for_status()
        return resp.content

    def insert_procedure_step(self, step_data: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a single step row into the Procedure Steps SharePoint list."""
        url = f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{self.list_id(PROCEDURE_STEPS_LIST)}/items"
        body = {"fields": step_data}
        resp = requests.post(url, headers=self._headers(), json=body, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def mark_file_processed(self, item_id: str, status_text: str = "AI processed over") -> bool:
        """Update the file's listItem field AIProcessed with fallback handling for co-authoring locks."""
        patch_url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{item_id}/listItem/fields"
        body = {"AIProcessed": status_text}

        # 1. Attempt direct patch
        try:
            resp = requests.patch(patch_url, headers=self._headers(), json=body, timeout=30)
            if resp.status_code in [200, 201]:
                return True
        except Exception:
            pass

        # 2. Attempt checkout -> patch -> checkin
        try:
            checkout_url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{item_id}/checkout"
            requests.post(checkout_url, headers=self._headers(), timeout=15)
            time.sleep(1)

            resp = requests.patch(patch_url, headers=self._headers(), json=body, timeout=30)

            checkin_url = f"https://graph.microsoft.com/v1.0/drives/{self.library_id}/items/{item_id}/checkin"
            requests.post(checkin_url, headers=self._headers(), json={"comment": "Marked AI processed over"}, timeout=15)
            return resp.status_code in [200, 201]
        except Exception as e:
            # File might be temporarily locked by SharePoint co-authoring or Office Online
            return False
