import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# --- Repository Configuration ---
VOLUME_PATH = Path(os.getenv("MTG_VOLUME_PATH", Path(__file__).resolve().parent / ".mtg-volume")).resolve()
DECK_REPO_PATH = os.getenv("DECK_REPO_PATH") or str(VOLUME_PATH / "decks")

# --- Scryfall API Configuration ---
SCRYFALL_API_BASE = "https://api.scryfall.com"
SCRYFALL_USER_AGENT = os.getenv(
    "SCRYFALL_USER_AGENT", "MTGGitDashApp/1.0"
)
SCRYFALL_DELAY = float(os.getenv("SCRYFALL_REQUEST_DELAY_MS", "100")) / 1000.0

# --- App Settings ---
DEBUG_MODE = os.getenv("MTG_DEBUG") == "1"
PORT = 8050
