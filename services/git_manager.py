import git
import os

def get_deck_repo(deck_path):
    """Initializes and returns a Git Repo object for a specific deck path if it's a repo."""
    if os.path.exists(os.path.join(deck_path, ".git")):
        return git.Repo(deck_path)
    return None

def get_branches(deck_path):
    """Returns branches for a specific deck repository."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return ["main"] # Fallback if not a git repo yet
    return sorted((branch.name for branch in repo.branches), key=lambda name: (name != 'main', name))

def checkout_branch(deck_path, branch_name):
    """Checks out a branch for a specific deck repository."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "Not a Git repository."

    if not repo.head.is_detached and repo.active_branch.name == branch_name:
        return f"On branch: {branch_name}"
    if repo.is_dirty(untracked_files=True):
        return "Warning: Commit or discard uncommitted changes before switching branches."

    try:
        repo.git.checkout(branch_name)
        return f"Checked out branch: {branch_name}"
    except Exception as e:
        return f"Error checking out branch: {str(e)}"

def get_active_branch(deck_path):
    """Gets the currently active branch name for a deck."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "unknown"
    return "HEAD (detached)" if repo.head.is_detached else repo.active_branch.name


def create_branch(deck_path, branch_name):
    """Creates a new branch and checks it out."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "Not a Git repository."

    try:
        if repo.is_dirty(untracked_files=True):
            return "Warning: Commit or discard changes before creating a branch."
        repo.git.checkout('-b', branch_name)
        return f"Created and switched to new branch: {branch_name}"
    except Exception as e:
        return f"Error creating branch: {str(e)}"

def commit_changes(deck_path, commit_message):
    """Stages all changes in the deck repo and commits them."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "Not a Git repository."

    if not repo.is_dirty(untracked_files=True):
        return "No changes to commit."

    try:
        # Stage all changes (including new untracked files)
        repo.git.add(A=True)
        # Commit
        repo.index.commit(commit_message or "Update deck")
        return f"Successfully committed: '{commit_message}'"
    except Exception as e:
        return f"Error committing: {str(e)}"

def init_deck_repo(deck_path):
    """Initializes a new Git repository at the given path."""
    try:
        return git.Repo.init(deck_path)
    except Exception:
        return None

def get_history(deck_path):
    """Return a bounded graph, commit choices, and working tree diff."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "Not a Git repository.", [], ""
    status = repo.git.status('--short') or "Working tree clean."
    if not repo.head.is_valid():
        return "No commits yet.", [], status
    graph = repo.git.log('--all', '--graph', '--decorate', '--oneline',
                         '--max-count=100', '--color=never')
    commits = [{"label": f"{c.hexsha[:8]} {c.summary}", "value": c.hexsha}
               for c in repo.iter_commits('HEAD', max_count=100) if len(c.parents) == 1]
    diff = repo.git.diff('HEAD', '--no-ext-diff', '--no-color')
    return graph, commits, status + ("\n\n" + diff if diff else "")


def delete_branch(deck_path, branch_name):
    repo = get_deck_repo(deck_path)
    if not repo:
        return False, "Not a Git repository."
    if branch_name == 'main':
        return False, "Cannot delete the main branch."
    if not branch_name or branch_name not in [b.name for b in repo.branches]:
        return False, "Select an existing branch."
    if not repo.head.is_detached and branch_name == repo.active_branch.name:
        return False, "Cannot delete the current branch. Switch branches first."
    try:
        repo.delete_head(branch_name, force=True)
        return True, f"Deleted branch '{branch_name}'."
    except git.GitCommandError as exc:
        return False, f"Branch was not deleted: {exc.stderr.strip()}"


def discard_changes(deck_path):
    """Restore tracked files to HEAD, preserving untracked files."""
    repo = get_deck_repo(deck_path)
    if not repo or not repo.head.is_valid():
        return False, "No committed version to restore."
    if repo.index.unmerged_blobs() or os.path.exists(os.path.join(repo.git_dir, 'MERGE_HEAD')):
        return False, "Finish or abort the merge before discarding changes."
    try:
        repo.git.restore('--source=HEAD', '--staged', '--worktree', '--', '.')
        return True, "Discarded tracked changes. Untracked files were preserved."
    except git.GitCommandError as exc:
        return False, f"Error discarding changes: {exc}"


def revert_commit(deck_path, commit_sha):
    """Undo a regular commit with a new commit, preserving history."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return False, "Not a Git repository."
    if repo.is_dirty(untracked_files=True):
        return False, "Commit or discard changes before reverting a commit."
    try:
        # Accept only full IDs exposed by history, never arbitrary revisions/options.
        import re
        if not commit_sha or not re.fullmatch(r'[0-9a-f]{40}', commit_sha):
            return False, "Select a commit to revert."
        commit = repo.commit(commit_sha)
        if len(commit.parents) != 1:
            return False, "Choose a regular commit; root and merge commits cannot be reverted here."
        if not repo.is_ancestor(commit, repo.head.commit):
            return False, "Choose a commit from the current branch's history."
        repo.git.revert('--no-edit', commit.hexsha)
        return True, f"Reverted {commit.hexsha[:8]} with a new commit."
    except (git.GitCommandError, ValueError) as exc:
        if os.path.exists(os.path.join(repo.git_dir, 'REVERT_HEAD')):
            repo.git.revert('--abort')
        return False, f"Revert failed: {exc}"


def get_committed_deck(deck_file_path):
    """Read HEAD without changing the index or working tree."""
    repo = get_deck_repo(os.path.dirname(deck_file_path))
    if not repo:
        return None
    if not repo.head.is_valid():
        return ''
    try:
        return (repo.head.commit.tree / os.path.basename(deck_file_path)).data_stream.read().decode('utf-8')
    except KeyError:
        return ''  # The working deck file has not been committed yet.


def get_commit_graph(deck_path, limit=100):
    """Return topological commits and local/remote/tag labels across all refs."""
    repo = get_deck_repo(deck_path)
    if not repo or not repo.head.is_valid():
        return []
    refs = {}
    for ref in repo.references:
        refs.setdefault(ref.commit.hexsha, []).append(ref.name)
    head = repo.head.commit.hexsha
    shas = repo.git.rev_list('--all', 'HEAD', '--topo-order', f'--max-count={limit}').splitlines()
    return [{
        'sha': commit.hexsha,
        'parents': [parent.hexsha for parent in commit.parents],
        'summary': commit.summary,
        'refs': sorted(refs.get(commit.hexsha, [])),
        'is_head': commit.hexsha == head,
    } for commit in (repo.commit(sha) for sha in shas)]


def preview_merge(deck_path, source, target):
    """Calculate the actual three-way merge tree without touching branches or files."""
    from collections import Counter
    from . import parser
    repo = get_deck_repo(deck_path)
    if not repo:
        return {'ok': False, 'message': 'Not a Git repository.'}
    branches = {branch.name: branch for branch in repo.branches}
    if source not in branches or target not in branches:
        return {'ok': False, 'message': 'Select existing source and target branches.'}
    if source == target:
        return {'ok': False, 'message': 'Source and target must be different branches.'}
    try:
        source_sha, target_sha = branches[source].commit.hexsha, branches[target].commit.hexsha
        tree_sha = repo.git.merge_tree('--write-tree', target_sha, source_sha).splitlines()[0]
        tree = repo.tree(tree_sha)
        tree.path = ''

        def read_deck(tree):
            try:
                contents = (tree / 'deck.txt').data_stream.read().decode('utf-8')
            except KeyError:
                contents = ''
            return parser.parse_deck_text(contents)

        before, after = read_deck(branches[target].commit.tree), read_deck(tree)
        changes = []
        for section in ('mainboard', 'sideboard'):
            old = Counter()
            new = Counter()
            names = {}
            for cards, counts in ((before[section], old), (after[section], new)):
                for card in cards:
                    key = card['name'].casefold()
                    names[key] = card['name']
                    counts[key] += card['qty']
            for name in sorted(old.keys() | new.keys()):
                delta = new[name] - old[name]
                if delta:
                    changes.append({'name': names[name], 'delta': delta, 'section': section})
        files = repo.git.diff('--name-only', target_sha, tree_sha, '--').splitlines()
        dirty = repo.is_dirty(untracked_files=True) or _merge_operation_active(repo)
        up_to_date = repo.is_ancestor(source_sha, target_sha)
        message = ('Commit or discard working changes and finish any Git operation before merging.' if dirty
                   else 'The target already contains this source branch.' if up_to_date
                   else f"Merge '{source}' into '{target}'. The app will switch to the target branch.")
        return {
            'ok': True, 'mode': 'merge', 'can_merge': not dirty and not up_to_date, 'message': message,
            'source': source, 'target': target, 'source_sha': source_sha, 'target_sha': target_sha,
            'tree_sha': tree_sha, 'deck_path': os.path.realpath(deck_path),
            'added': sum(c['delta'] for c in changes if c['delta'] > 0),
            'removed': sum(-c['delta'] for c in changes if c['delta'] < 0),
            'changes': changes, 'files': files,
            'commander_before': before['mainboard'][0]['name'] if before['mainboard'] else None,
            'commander_after': after['mainboard'][0]['name'] if after['mainboard'] else None,
        }
    except git.GitCommandError as exc:
        detail = exc.stdout or exc.stderr or str(exc)
        if 'conflict' in detail.lower():
            message = 'These branches have merge conflicts. Resolve them before merging, or choose Replace target deck to use the source deck instead.'
        elif 'unrelated histories' in detail.lower():
            message = 'These branches have unrelated histories. Choose Replace target deck to copy the source deck without merging histories.'
        else:
            message = f'Merge preview is unavailable: {(exc.stderr or str(exc))[:400]}'
        return {'ok': False, 'mode': 'merge', 'message': message}
    except (ValueError, UnicodeError) as exc:
        return {'ok': False, 'message': f'Unable to preview merge: {exc}'}


def _merge_operation_active(repo):
    return any(os.path.exists(os.path.join(repo.git_dir, name)) for name in (
        'MERGE_HEAD', 'REVERT_HEAD', 'CHERRY_PICK_HEAD', 'rebase-merge', 'rebase-apply'))


def merge_branches(deck_path, source, target, expected):
    """Merge only the source and target revisions that the user previewed."""
    preview = preview_merge(deck_path, source, target)
    if not preview.get('ok') or not preview.get('can_merge'):
        return False, preview['message']
    keys = ('deck_path', 'source', 'target', 'source_sha', 'target_sha', 'tree_sha')
    if not expected or any(preview[key] != expected.get(key) for key in keys):
        return False, 'The branches changed since this preview. Select the branches again to refresh it.'
    repo = get_deck_repo(deck_path)
    original = repo.head.commit.hexsha if repo.head.is_detached else repo.active_branch.name
    started = False
    try:
        repo.git.checkout(target)
        if repo.head.commit.hexsha != preview['target_sha'] or repo.is_dirty(untracked_files=True):
            raise ValueError('The target changed. Refresh the preview before merging.')
        started = True
        repo.git.merge('--no-edit', preview['source_sha'])
        return True, f"Merged '{source}' into '{target}'. Now on '{target}'."
    except (git.GitCommandError, ValueError) as exc:
        if started and os.path.exists(os.path.join(repo.git_dir, 'MERGE_HEAD')):
            repo.git.merge('--abort')
        try:
            repo.git.checkout(original)
        except git.GitCommandError:
            pass
        return False, f'Merge failed: {exc}'


RESTORE_FILES = ('deck.txt', 'meta.json')


def get_restore_commits(deck_path, limit=100):
    """Include root and merge snapshots from the current branch's history."""
    repo = get_deck_repo(deck_path)
    if not repo or not repo.head.is_valid():
        return []
    return [{'label': f'{commit.hexsha[:8]} {commit.summary}', 'value': commit.hexsha}
            for commit in repo.iter_commits('HEAD', max_count=limit)]


def preview_deck_restore(deck_path, commit_sha):
    """Compare the current deck with a historical snapshot without modifying it."""
    import re
    from collections import Counter
    from . import parser
    repo = get_deck_repo(deck_path)
    if not repo or not repo.head.is_valid():
        return {'ok': False, 'message': 'No committed deck to restore.'}
    if repo.head.is_detached:
        return {'ok': False, 'message': 'Check out a branch before restoring a deck.'}
    if not commit_sha or not re.fullmatch(r'[0-9a-f]{40}', commit_sha):
        return {'ok': False, 'message': 'Select a commit to restore.'}
    try:
        selected = repo.commit(commit_sha)
        if not repo.is_ancestor(selected, repo.head.commit):
            return {'ok': False, 'message': 'Select a commit from the current branch history.'}
        head = repo.head.commit

        def snapshot(commit):
            result = {}
            for name in RESTORE_FILES:
                try:
                    blob = commit.tree / name
                    result[name] = {'id': f'{blob.mode}:{blob.hexsha}', 'text': blob.data_stream.read().decode('utf-8')}
                except KeyError:
                    result[name] = None
            return result

        before_files, after_files = snapshot(head), snapshot(selected)
        if after_files['deck.txt'] is None:
            return {'ok': False, 'message': 'The selected commit does not contain deck.txt.'}
        before = parser.parse_deck_text(before_files['deck.txt']['text'] if before_files['deck.txt'] else '')
        after = parser.parse_deck_text(after_files['deck.txt']['text'])
        changes = []
        for section in ('mainboard', 'sideboard'):
            old, new, names = Counter(), Counter(), {}
            for cards, counts in ((before[section], old), (after[section], new)):
                for card in cards:
                    name = card['name'].casefold()
                    names[name] = card['name']
                    counts[name] += card['qty']
            for name in sorted(old.keys() | new.keys()):
                delta = new[name] - old[name]
                if delta:
                    changes.append({'name': names[name], 'delta': delta, 'section': section})
        files = [name for name in RESTORE_FILES
                 if (before_files[name] or {}).get('id') != (after_files[name] or {}).get('id')]
        dirty = repo.is_dirty(untracked_files=True) or _merge_operation_active(repo)
        message = ('Commit or discard uncommitted changes and finish any Git operation before restoring.' if dirty
                   else 'The deck already matches this commit.' if not files
                   else f'Restore the deck to {selected.hexsha[:8]}: {selected.summary}. Later changes will be undone in a new commit.')
        return {
            'ok': True, 'can_restore': bool(files) and not dirty, 'message': message,
            'deck_path': os.path.realpath(deck_path), 'branch': repo.active_branch.name,
            'head_sha': head.hexsha, 'commit_sha': selected.hexsha,
            'summary': selected.summary, 'files': files,
            'metadata_removed': 'meta.json' in files and after_files['meta.json'] is None,
            'changes': changes,
            'added': sum(c['delta'] for c in changes if c['delta'] > 0),
            'removed': sum(-c['delta'] for c in changes if c['delta'] < 0),
            'commander_before': before['mainboard'][0]['name'] if before['mainboard'] else None,
            'commander_after': after['mainboard'][0]['name'] if after['mainboard'] else None,
        }
    except (git.GitCommandError, ValueError, UnicodeError) as exc:
        return {'ok': False, 'message': f'Unable to preview deck restore: {exc}'}


def restore_deck_to_commit(deck_path, commit_sha, expected):
    """Make a new commit restoring only the reviewed deck and metadata files."""
    preview = preview_deck_restore(deck_path, commit_sha)
    if not preview.get('ok') or not preview.get('can_restore'):
        return False, preview['message']
    if not expected or any(preview[key] != expected.get(key) for key in (
            'deck_path', 'branch', 'head_sha', 'commit_sha')):
        return False, 'The deck or branch changed since the preview. Preview the restore again.'
    repo = get_deck_repo(deck_path)
    try:
        repo.git.restore(f'--source={commit_sha}', '--staged', '--worktree', '--', *preview['files'])
        repo.index.commit(f"Restore deck to {commit_sha[:8]}: {preview['summary']}")
        return True, f'Restored deck to {commit_sha[:8]} in a new commit. All previous commits are preserved.'
    except Exception as exc:
        # A clean working tree was required, so the original HEAD is the exact
        # rollback state for these files. Never reset unrelated repository files.
        if repo.head.commit.hexsha != preview['head_sha']:
            return False, f'A restore commit was created, but a later step failed: {exc}'
        try:
            repo.git.restore(f"--source={preview['head_sha']}", '--staged', '--worktree', '--', *preview['files'])
        except git.GitCommandError as rollback_error:
            return False, f'Restore failed: {exc}. Could not restore the prior files: {rollback_error}'
        return False, f'Restore failed; the prior deck was restored: {exc}'


def preview_branch_replacement(deck_path, source, target):
    """Compare source deck files directly with target; no merge ancestry is added."""
    from collections import Counter
    from . import parser
    repo = get_deck_repo(deck_path)
    if not repo:
        return {'ok': False, 'mode': 'replace', 'message': 'Not a Git repository.'}
    branches = {branch.name: branch for branch in repo.branches}
    if source not in branches or target not in branches or source == target:
        return {'ok': False, 'mode': 'replace', 'message': 'Choose different existing source and target branches.'}
    try:
        source_commit, target_commit = branches[source].commit, branches[target].commit

        def snapshot(commit):
            result = {}
            for name in RESTORE_FILES:
                try:
                    blob = commit.tree / name
                    result[name] = (blob.mode, blob.hexsha, blob.data_stream.read().decode('utf-8'))
                except KeyError:
                    result[name] = None
            return result

        before_files, after_files = snapshot(target_commit), snapshot(source_commit)
        if after_files['deck.txt'] is None:
            return {'ok': False, 'mode': 'replace', 'message': 'The source branch does not contain deck.txt.'}
        before = parser.parse_deck_text(before_files['deck.txt'][2] if before_files['deck.txt'] else '')
        after = parser.parse_deck_text(after_files['deck.txt'][2])
        changes = []
        for section in ('mainboard', 'sideboard'):
            old, new, names = Counter(), Counter(), {}
            for cards, counts in ((before[section], old), (after[section], new)):
                for card in cards:
                    key = card['name'].casefold()
                    names[key] = card['name']
                    counts[key] += card['qty']
            for name in sorted(old.keys() | new.keys()):
                delta = new[name] - old[name]
                if delta:
                    changes.append({'name': names[name], 'delta': delta, 'section': section})
        files = [name for name in RESTORE_FILES if before_files[name] != after_files[name]]
        dirty = repo.is_dirty(untracked_files=True) or _merge_operation_active(repo)
        message = ('Commit or discard uncommitted changes and finish any Git operation before replacing a deck.' if dirty
                   else 'The target deck already matches the source branch.' if not files
                   else f"Replace the deck and metadata in '{target}' with '{source}' in a new commit. The app will switch to '{target}'.")
        return {
            'ok': True, 'mode': 'replace', 'can_replace': bool(files) and not dirty,
            'message': message, 'deck_path': os.path.realpath(deck_path),
            'source': source, 'target': target,
            'source_sha': source_commit.hexsha, 'target_sha': target_commit.hexsha,
            'files': files, 'changes': changes,
            'metadata_removed': 'meta.json' in files and after_files['meta.json'] is None,
            'added': sum(c['delta'] for c in changes if c['delta'] > 0),
            'removed': sum(-c['delta'] for c in changes if c['delta'] < 0),
            'commander_before': before['mainboard'][0]['name'] if before['mainboard'] else None,
            'commander_after': after['mainboard'][0]['name'] if after['mainboard'] else None,
        }
    except (git.GitCommandError, ValueError, UnicodeError) as exc:
        return {'ok': False, 'mode': 'replace', 'message': f'Unable to preview replacement: {exc}'}


def replace_target_deck(deck_path, source, target, expected):
    """Commit source deck files onto target without marking source as merged."""
    preview = preview_branch_replacement(deck_path, source, target)
    if not preview.get('ok') or not preview.get('can_replace'):
        return False, preview['message']
    if not expected or any(preview[key] != expected.get(key) for key in (
            'mode', 'deck_path', 'source', 'target', 'source_sha', 'target_sha')):
        return False, 'The branches or operation changed since the preview. Preview the replacement again.'
    repo = get_deck_repo(deck_path)
    original = repo.head.commit.hexsha if repo.head.is_detached else repo.active_branch.name
    changed_files = False
    try:
        repo.git.checkout(target)
        if repo.head.commit.hexsha != preview['target_sha'] or repo.is_dirty(untracked_files=True):
            raise ValueError('The target changed. Preview the replacement again.')
        changed_files = True
        repo.git.restore(f"--source={preview['source_sha']}", '--staged', '--worktree', '--', *preview['files'])
        repo.index.commit(f"Replace deck in {target} with {source} ({preview['source_sha'][:8]})")
        return True, f"Replaced deck in '{target}' with '{source}' in a new commit. Source was not recorded as merged."
    except Exception as exc:
        if changed_files:
            if repo.head.commit.hexsha != preview['target_sha']:
                return False, f'A replacement commit was created, but a later step failed: {exc}'
            try:
                repo.git.restore(f"--source={preview['target_sha']}", '--staged', '--worktree', '--', *preview['files'])
            except git.GitCommandError as rollback_error:
                return False, f'Replacement failed: {exc}. Could not restore the prior files: {rollback_error}'
        try:
            repo.git.checkout(original)
        except git.GitCommandError:
            pass
        return False, f'Replacement failed; prior files were preserved: {exc}'
