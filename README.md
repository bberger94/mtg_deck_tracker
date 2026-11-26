# Git Deck Manager

## Desktop downloads

Download the archive for your system from [GitHub Releases](https://github.com/bberger94/mtg_deck_tracker/releases). Extract the archive and open **Git Deck Manager**. On first launch, choose the folder that contains your deck repositories, or select an empty folder to start a new library. The app remembers your choice and opens in your default browser. Use the desktop window to change folders or quit.

The archive includes Python and Git. Card search, artwork, and shopping still use internet services. The desktop app runs locally and keeps deck files in the folder you choose.

There are separate downloads for Apple silicon, Intel Macs, Windows x64, and Linux x64. Keep the extracted application folder together. The builds are unsigned for distribution, so your system may prompt before opening them.

## Release a desktop build

Run **Desktop downloads** from the repository's Actions tab to build and check archives without publishing. Push a version tag such as `v0.1.0` to publish the checked archives and their SHA-256 checksums to GitHub Releases. If the repository is private, downloads require repository access.

The release includes source for the bundled Unix Git build. The Windows archive includes the upstream MinGit distribution and its notices. Its source and build instructions are available from [Git for Windows](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.1) and the [Git for Windows SDK](https://github.com/git-for-windows/git-sdk-64).

## Run from source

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
