"""Native folder picker and browser launcher for portable desktop builds."""

import json
import logging
import os
import sys
import traceback
import webbrowser
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Thread
from urllib.request import urlopen


APP_NAME = 'Git Deck Manager'
RESOURCES = Path(__file__).resolve().parent


def data_directory():
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / APP_NAME
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local')) / APP_NAME
    return Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'git-deck-manager'


def load_folder(settings):
    try:
        path = Path(json.loads(settings.read_text(encoding='utf-8'))['folder'])
        return path if path.is_absolute() and path.is_dir() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_folder(settings, folder):
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=settings.parent, delete=False) as temp:
        json.dump({'folder': str(folder)}, temp)
    try:
        os.replace(temp.name, settings)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def configure_git():
    if not getattr(sys, 'frozen', False):
        return
    git_root = RESOURCES / 'git-runtime'
    command = git_root / ('cmd/git.exe' if sys.platform == 'win32' else 'bin/git')
    if not command.is_file():
        raise RuntimeError('Bundled Git could not be found. Extract the full download again.')
    os.environ['GIT_PYTHON_GIT_EXECUTABLE'] = str(command)
    os.environ['PATH'] = str(command.parent) + os.pathsep + os.environ.get('PATH', os.defpath)
    if sys.platform != 'win32':
        os.environ['GIT_EXEC_PATH'] = str(command.parent)
        os.environ['GIT_TEMPLATE_DIR'] = str(git_root / 'share' / 'git-core' / 'templates')


class LocalApp:
    def __init__(self, folder, data):
        from flask import abort, request

        configure_git()
        os.environ['DECK_REPO_PATH'] = str(folder)
        os.environ['MTG_CARD_CACHE'] = str(data / 'cards.json')
        # Config and GitPython read the selected path and executable on import.
        import app as module

        module.DECK_REPO_PATH = module.deck_manager.DECK_REPO_PATH = str(folder)
        self.app = module.app
        self.server = None
        self.thread = None
        self.url = ''

        @self.app.server.before_request
        def local_requests_only():
            if request.host != self.url.removeprefix('http://'):
                abort(403)
            if request.method == 'POST' and request.headers.get('Origin') != self.url:
                abort(403)

        self.start()

    def start(self):
        from werkzeug.serving import make_server

        self.server = make_server('127.0.0.1', 0, self.app.server)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def change_folder(self, folder):
        import app as module

        self.close()
        module.DECK_REPO_PATH = module.deck_manager.DECK_REPO_PATH = str(folder)
        self.app.layout = module.layout.build_app_layout(module.deck_manager.get_deck_catalog())
        self.start()


def check_installation():
    """Exercise the packaged server and Git executable without opening a GUI."""
    with TemporaryDirectory() as directory:
        root = Path(directory)
        print('Starting the packaged application', flush=True)
        running = LocalApp(root, root)
        try:
            from app import deck_manager, git_manager
            print(f'Checking repository operations with {git_manager.git.Git().version()}', flush=True)
            deck_id = deck_manager.new_deck_id()
            ok, message = deck_manager._save_new_deck(
                'Desktop check', deck_id, '1 Sol Ring (TST) 1\n', 'Desktop check')
            if not ok:
                raise RuntimeError(message)
            with git_manager.get_deck_repo(root / deck_id) as repo:
                repo.git.checkout('-b', 'desktop-check')
                (root / deck_id / 'deck.txt').write_text('2 Sol Ring (TST) 1\n', encoding='utf-8')
                repo.index.add(['deck.txt'])
                repo.index.commit('Add a card')
            preview = git_manager.preview_merge(root / deck_id, 'desktop-check', 'main')
            if not preview.get('can_merge'):
                raise RuntimeError(f'Bundled Git could not preview a merge: {preview}')
            running.change_folder(root)
            endpoints = ['/', '/_dash-layout', '/assets/styles.css']
            if getattr(sys, 'frozen', False):
                endpoints.append('/assets/00-bootstrap.min.css')
            for endpoint in endpoints:
                print(f'Checking {endpoint}', flush=True)
                with urlopen(running.url + endpoint, timeout=10) as response:
                    if response.status != 200:
                        raise RuntimeError(f'App could not serve {endpoint}')
                    if endpoint == '/_dash-layout' and b'Desktop check' not in response.read():
                        raise RuntimeError('The deck library did not render the test repository')
        finally:
            running.close()


def run_check(log_path):
    # A traceback escaping a Windows GUI entry point can open a modal dialog.
    from contextlib import redirect_stderr, redirect_stdout

    with open(log_path, 'w', encoding='utf-8', buffering=1) as log:
        with redirect_stdout(log), redirect_stderr(log):
            try:
                check_installation()
            except BaseException:
                traceback.print_exc()
                return 1
    return 0


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.resizable(True, False)
    root.withdraw()
    data = data_directory()
    running = None
    try:
        data.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=data / 'desktop.log', level=logging.WARNING)
        settings = data / 'settings.json'
        folder = load_folder(settings)

        def choose_folder(initial=None):
            path = filedialog.askdirectory(parent=root, title='Choose your deck folder',
                                           initialdir=str(initial or Path.home()), mustexist=True)
            return Path(path).resolve() if path else None

        if folder is None:
            folder = choose_folder()
            if folder is None:
                return
            save_folder(settings, folder)

        running = LocalApp(folder, data)
        frame = ttk.Frame(root, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Deck folder').pack(anchor='w')
        selected = tk.StringVar(value=str(folder))
        ttk.Entry(frame, textvariable=selected, state='readonly', width=58).pack(fill='x', pady=(4, 16))
        controls = ttk.Frame(frame)
        controls.pack(fill='x')

        def open_app():
            if not webbrowser.open(running.url):
                messagebox.showinfo(APP_NAME, f'Open {running.url} in your browser.', parent=root)

        def change_folder():
            choice = choose_folder(selected.get())
            if choice is None or str(choice) == selected.get():
                return
            try:
                running.change_folder(choice)
                save_folder(settings, choice)
            except Exception:
                logging.exception('Could not switch deck folders')
                messagebox.showerror(APP_NAME, 'Could not open that folder. Restart the app to try again.',
                                     parent=root)
                root.quit()
                return
            selected.set(str(choice))
            open_app()

        ttk.Button(controls, text='Open in browser', command=open_app).pack(side='left')
        ttk.Button(controls, text='Change folder…', command=change_folder).pack(side='left', padx=8)
        ttk.Button(controls, text='Quit', command=root.quit).pack(side='right')
        root.protocol('WM_DELETE_WINDOW', root.quit)
        root.deiconify()
        root.after_idle(open_app)
        root.mainloop()
    except Exception:
        logging.exception('Desktop app could not start')
        messagebox.showerror(APP_NAME, f'Could not start the app.\n\nLog file: {data / "desktop.log"}',
                             parent=root)
    finally:
        if running and running.thread and running.thread.is_alive():
            running.close()
        root.destroy()


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--check':
        raise SystemExit(run_check(sys.argv[2]))
    elif sys.stdout is None or sys.stderr is None:
        # The Windows windowed bootloader leaves these streams unset.
        data = data_directory()
        data.mkdir(parents=True, exist_ok=True)
        with (data / 'desktop.log').open('a', encoding='utf-8', buffering=1) as log:
            sys.stdout = sys.stdout or log
            sys.stderr = sys.stderr or log
            main()
    else:
        main()
