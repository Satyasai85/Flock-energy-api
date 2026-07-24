import os

from dotenv import load_dotenv


load_dotenv()

PORTAL_BASE_URL = os.getenv("PORTAL_BASE_URL", "https://urja-ops.flockenergy.tech")
PORTAL_EMAIL = os.getenv("PORTAL_EMAIL")
PORTAL_PASSWORD = os.getenv("PORTAL_PASSWORD")

if not PORTAL_EMAIL or not PORTAL_PASSWORD:
    raise RuntimeError(
        "PORTAL_EMAIL and PORTAL_PASSWORD must be set in the environment. "
        "Use a local .env file or Render environment variables."
    )
