# Git Deck Manager

Run the local app with Python and Git installed:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:8050 to see all decks in the configured directory.

`DECK_REPO_PATH` in `.env` points to your local deck repository directory. It defaults to `.mtg-volume/decks` beside the app, or the `decks` subdirectory of `MTG_VOLUME_PATH` if set.

New deck folders use the same ID as their `/decks/<id>` URL. The display name lives in the deck's metadata, so multiple decks can have the same name. Older named folders remain usable through their existing URLs.

If you used the account prototype, its SQLite database remains on disk. The local app opens your deck folders directly.
