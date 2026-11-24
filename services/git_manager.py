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
    return [branch.name for branch in repo.branches]

def checkout_branch(deck_path, branch_name):
    """Checks out a branch for a specific deck repository."""
    repo = get_deck_repo(deck_path)
    if not repo:
        return "Not a Git repository."

    if repo.is_dirty():
        return "Warning: Uncommitted changes in this deck!"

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

def merge_branch(deck_path, branch_to_merge):
    repo = get_deck_repo(deck_path)
    if not repo:
        return False, "Not a Git repository."
    if repo.is_dirty(untracked_files=True) or os.path.exists(os.path.join(repo.git_dir, 'MERGE_HEAD')):
        return False, "Commit changes and finish any merge before merging."
    try:
        repo = git.Repo(deck_path)
        # Attempt to merge the target branch into the current active branch
        repo.git.merge(branch_to_merge)
        return True, f"Successfully merged '{branch_to_merge}' into current branch."
    except Exception as e:
        # If a conflict or error occurs, abort the merge to keep the repo clean
        try:
            repo.git.merge("--abort")
        except:
            pass
        return False, f"Merge failed (conflict or error): {str(e)}"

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
