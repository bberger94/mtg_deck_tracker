import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import git
from services import git_manager as gm

OLD = '1 Commander (TST) 1\n2 Forest (TST) 2 *F*\nSIDEBOARD:\n1 Side Card (TST) 4\n'
NEW = '1 New Commander (TST) 5\n1 Forest (TST) 2\n3 New Card (TST) 3\nSIDEBOARD:\n2 Side Card (TST) 4\n'


class RestoreSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.repo = git.Repo.init(self.path)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.deck = self.path / 'deck.txt'
        self.meta = self.path / 'meta.json'
        self.notes = self.path / 'notes.txt'
        self.deck.write_text(OLD)
        self.meta.write_text('{"name": "Old deck"}\n')
        self.notes.write_text('old notes')
        self.original = self.commit('Original deck')
        self.deck.write_text(NEW)
        self.meta.write_text('{"name": "New deck"}\n')
        self.notes.write_text('keep these current notes')
        self.commit('Later deck edits')
        self.deck.write_text(NEW + '1 Another Side Card (TST) 6\n')
        self.commit('Another later edit')

    def commit(self, message):
        self.repo.git.add(A=True)
        return self.repo.index.commit(message)

    def preview(self):
        return gm.preview_deck_restore(str(self.path), self.original.hexsha)

    def state(self):
        return (self.repo.head.commit.hexsha, self.deck.read_bytes(),
                self.meta.read_bytes() if self.meta.exists() else None,
                self.repo.git.status('--porcelain'))

    def test_preview_then_restore_appends_commit_and_preserves_other_files(self):
        before = self.state()
        count = len(list(self.repo.iter_commits()))
        preview = self.preview()
        self.assertTrue(preview['can_restore'], preview)
        self.assertEqual((preview['added'], preview['removed']), (2, 6))
        self.assertEqual(set(preview['files']), {'deck.txt', 'meta.json'})
        self.assertEqual(preview['commander_after'], 'Commander')
        self.assertEqual(self.state(), before)
        success, message = gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)
        self.assertTrue(success, message)
        self.assertEqual(self.deck.read_text(), OLD)
        self.assertEqual(self.meta.read_text(), '{"name": "Old deck"}\n')
        self.assertEqual(self.notes.read_text(), 'keep these current notes')
        self.assertEqual(len(list(self.repo.iter_commits())), count + 1)
        self.assertEqual(self.repo.head.commit.parents[0].hexsha, before[0])
        self.assertTrue(self.repo.is_ancestor(before[0], self.repo.head.commit))
        self.assertFalse(self.repo.is_dirty(untracked_files=True))

    def test_metadata_absent_in_snapshot_is_removed(self):
        self.meta.unlink()
        no_meta = self.commit('Deck without metadata')
        self.meta.write_text('{"name": "Later metadata"}')
        self.commit('Add metadata')
        preview = gm.preview_deck_restore(str(self.path), no_meta.hexsha)
        self.assertTrue(preview['metadata_removed'])
        self.assertTrue(gm.restore_deck_to_commit(str(self.path), no_meta.hexsha, preview)[0])
        self.assertFalse(self.meta.exists())
        self.assertFalse(self.repo.is_dirty(untracked_files=True))

    def test_dirty_worktree_blocks_restore_and_preserves_edits(self):
        preview = self.preview()
        self.deck.write_text('unsaved edit')
        before = self.state()
        self.assertFalse(self.preview()['can_restore'])
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)[0])
        self.assertEqual(self.state(), before)

    def test_staged_and_untracked_changes_block_restore(self):
        preview = self.preview()
        self.deck.write_text('staged edit')
        self.repo.index.add(['deck.txt'])
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)[0])
        self.assertEqual(self.deck.read_text(), 'staged edit')
        self.repo.git.restore('--source=HEAD', '--staged', '--worktree', '--', 'deck.txt')
        (self.path / 'untracked.txt').write_text('preserve me')
        self.assertFalse(self.preview()['can_restore'])
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)[0])
        self.assertEqual((self.path / 'untracked.txt').read_text(), 'preserve me')

    def test_stale_head_or_branch_rejects_old_preview(self):
        preview = self.preview()
        self.notes.write_text('latest notes')
        self.commit('New HEAD after preview')
        before = self.state()
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)[0])
        self.assertEqual(self.state(), before)
        preview = self.preview()
        self.repo.git.checkout('-b', 'another-branch')
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)[0])
        self.assertEqual(self.state(), before)

    def test_commit_failure_rolls_back_deck_and_added_metadata(self):
        self.meta.unlink()
        self.commit('Delete metadata')
        preview = self.preview()
        before = self.state()
        with patch('git.index.base.IndexFile.commit', side_effect=RuntimeError('Commit failed')):
            success, message = gm.restore_deck_to_commit(str(self.path), self.original.hexsha, preview)
        self.assertFalse(success)
        self.assertIn('prior deck was restored', message)
        self.assertEqual(self.state(), before)
        self.assertFalse(self.meta.exists())
        self.assertFalse(self.repo.is_dirty(untracked_files=True))

    def test_root_and_merge_commits_are_restorable_snapshots(self):
        self.assertIn(self.original.hexsha, [c['value'] for c in gm.get_restore_commits(str(self.path))])
        active = self.repo.active_branch.name
        self.repo.git.checkout('-b', 'feature')
        (self.path / 'feature.txt').write_text('feature')
        self.commit('Feature')
        self.repo.git.checkout(active)
        self.notes.write_text('main notes')
        self.commit('Main work')
        self.repo.git.merge('--no-ff', 'feature', '-m', 'Merge feature')
        merged = self.repo.head.commit
        self.deck.write_text(OLD)
        self.commit('Change after merge')
        preview = gm.preview_deck_restore(str(self.path), merged.hexsha)
        self.assertTrue(preview['can_restore'])
        self.assertIn(merged.hexsha, [c['value'] for c in gm.get_restore_commits(str(self.path))])
        self.assertTrue(gm.restore_deck_to_commit(str(self.path), merged.hexsha, preview)[0])
        self.assertIn('New Commander', self.deck.read_text())

    def test_noop_invalid_selection_and_missing_confirmation_are_blocked(self):
        self.assertFalse(gm.preview_deck_restore(str(self.path), self.repo.head.commit.hexsha)['can_restore'])
        self.assertFalse(gm.preview_deck_restore(str(self.path), 'HEAD~2')['ok'])
        self.assertFalse(gm.restore_deck_to_commit(str(self.path), self.original.hexsha, None)[0])

    def test_cancel_preview_leaves_repository_unchanged(self):
        import app
        before = self.state()
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='cancel-restore-btn')):
            result = app.manage_restore_preview(1, 1, self.original.hexsha, 'deck', True, None)
        self.assertTrue(result[0])
        self.assertIsNone(result[1])
        self.assertEqual(self.state(), before)


if __name__ == '__main__':
    unittest.main()
