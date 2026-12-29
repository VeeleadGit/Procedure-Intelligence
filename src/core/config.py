import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env for local runs only. In Azure the values come from the Function App settings.
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")


def _require(name: str) -> str:
    """Read a required setting; fail fast with a clear error."""
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required setting '{name}'.")
    return value


# The only SharePoint value a customer enters. Libraries and lists are found by the names below.
SHAREPOINT_SITE_URL = _require("SHAREPOINT_SITE_URL").rstrip("/")

# Fixed web addresses inside the site (they never change when a list's display name is renamed).
PROCEDURES_LIBRARY = "Procedures"
PROCEDURE_STEPS_LIST = "Lists/ProcedureSteps"
CONVERSATIONS_LIST = "Lists/ReviewerConversations"
FEEDBACK_LIST = "Lists/ProcedureFeedback"
APP_CONFIG_LIST = "Lists/AppConfiguration"

# Azure OpenAI
AZURE_OPENAI_ENDPOINT = _require("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_DEPLOYMENT = _require("AZURE_OPENAI_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")

# Local development only. In Azure these are absent and the managed identity is used instead.
AZURE_OPENAI_KEY = os.getenv("AZURE_OPENAI_KEY", "")
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID", "")
AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID", "")
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET", "")

# Set by the template
HOURLY_SCAN = os.getenv("HOURLY_SCAN", "false").lower() == "true"
FUNCTION_APP_RESOURCE_ID = os.getenv("FUNCTION_APP_RESOURCE_ID", "")
INSTALLED_AT = os.getenv("INSTALLED_AT", "")
TEMPLATE_VERSION = os.getenv("TEMPLATE_VERSION", "")
