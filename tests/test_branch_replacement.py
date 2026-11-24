import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import git
from services import git_manager as gm


class BranchReplacementTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.repo = git.Repo.init(self.path)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.deck, self.meta, self.notes = [self.path / name for name in ('deck.txt', 'meta.json', 'notes.txt')]
        self.deck.write_text('1 Commander (TST) 1\n')
        self.meta.write_text('{"name":"Base"}')
        self.notes.write_text('base notes')
        self.base = self.commit('Base')
        self.main = self.repo.active_branch.name
        self.repo.git.checkout('-b', 'feat1')
        self.deck.write_text('1 Commander (TST) 1\n1 Feature One (TST) 2\n')
        self.feat1 = self.commit('Feature one')
        self.repo.git.checkout(self.main)
        self.repo.git.merge('feat1')
        self.repo.create_head('feat2', self.base)
        self.repo.git.checkout('feat2')
        self.source_deck = '1 Commander (TST) 1\n3 Feature Two (TST) 3\nSIDEBOARD:\n2 Side Card (TST) 4\n'
        self.deck.write_text(self.source_deck)
        self.meta.write_text('{"name":"Feature Two Deck"}')
        self.notes.write_text('source notes')
        (self.path / 'source-only.txt').write_text('must not be copied')
        self.feat2 = self.commit('Feature two')
        self.repo.git.checkout(self.main)
        self.meta.write_text('{"name":"Main Deck"}')
        self.notes.write_text('keep main notes')
        self.commit('Target metadata and notes')

    def commit(self, message):
        self.repo.git.add(A=True)
        return self.repo.index.commit(message)

    def state(self):
        return (self.repo.active_branch.name, self.repo.head.commit.hexsha,
                self.deck.read_bytes(), self.meta.read_bytes() if self.meta.exists() else None,
                self.repo.git.status('--porcelain'))

    def test_preview_is_exact_target_difference_without_mutation(self):
        before = self.state()
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        self.assertTrue(preview['can_replace'])
        self.assertEqual((preview['added'], preview['removed']), (5, 1))
        self.assertEqual(set(preview['files']), {'deck.txt', 'meta.json'})
        self.assertEqual({c['name'] for c in preview['changes']}, {'Feature One', 'Feature Two', 'Side Card'})
        self.assertEqual(self.state(), before)

    def test_replacement_overwrites_deck_preserves_history_and_other_files(self):
        self.repo.git.checkout('-b', 'viewing')
        before = {b.name: b.commit.hexsha for b in self.repo.branches}
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        success, message = gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)
        self.assertTrue(success, message)
        self.assertEqual(self.repo.active_branch.name, self.main)
        self.assertEqual(self.deck.read_text(), self.source_deck)
        self.assertEqual(self.meta.read_text(), '{"name":"Feature Two Deck"}')
        self.assertEqual(self.notes.read_text(), 'keep main notes')
        self.assertFalse((self.path / 'source-only.txt').exists())
        self.assertEqual([p.hexsha for p in self.repo.head.commit.parents], [before[self.main]])
        self.assertTrue(self.repo.is_ancestor(self.feat1, self.repo.head.commit))
        self.assertFalse(self.repo.is_ancestor(self.feat2, self.repo.head.commit))
        for branch in ('feat1', 'feat2', 'viewing'):
            self.assertEqual(self.repo.heads[branch].commit.hexsha, before[branch])
        self.assertFalse(self.repo.is_dirty(untracked_files=True))

    def test_replacement_can_proceed_when_normal_merge_conflicts(self):
        self.assertFalse(gm.preview_merge(str(self.path), 'feat2', self.main)['ok'])
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        self.assertTrue(preview['can_replace'])
        self.assertTrue(gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)[0])

    def test_source_without_metadata_removes_target_metadata(self):
        self.repo.git.checkout('feat2')
        self.meta.unlink()
        self.commit('Remove source metadata')
        self.repo.git.checkout(self.main)
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        self.assertTrue(preview['metadata_removed'])
        self.assertTrue(gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)[0])
        self.assertFalse(self.meta.exists())

    def test_stale_source_and_wrong_operation_are_rejected(self):
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        wrong = dict(preview, mode='merge')
        before = self.state()
        self.assertFalse(gm.replace_target_deck(str(self.path), 'feat2', self.main, wrong)[0])
        self.assertEqual(self.state(), before)
        self.repo.git.checkout('feat2')
        self.deck.write_text(self.source_deck + '1 Later Side Card (TST) 5\n')
        self.commit('Later source work')
        self.repo.git.checkout(self.main)
        before = self.state()
        self.assertFalse(gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)[0])
        self.assertEqual(self.state(), before)

    def test_dirty_and_noop_replacements_are_disabled(self):
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        self.deck.write_text('unsaved')
        before = self.state()
        self.assertFalse(gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)[0])
        self.assertEqual(self.state(), before)
        self.repo.git.restore('--source=HEAD', '--worktree', '--', 'deck.txt')
        self.repo.create_head('identical')
        self.assertFalse(gm.preview_branch_replacement(str(self.path), 'identical', self.main)['can_replace'])

    def test_commit_failure_rolls_back_and_returns_to_original_branch(self):
        self.repo.git.checkout('feat2')
        before = self.state()
        target = self.repo.heads[self.main].commit.hexsha
        preview = gm.preview_branch_replacement(str(self.path), 'feat2', self.main)
        with patch('git.index.base.IndexFile.commit', side_effect=RuntimeError('Commit failed')):
            success, message = gm.replace_target_deck(str(self.path), 'feat2', self.main, preview)
        self.assertFalse(success)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.repo.heads[self.main].commit.hexsha, target)

    def test_dialog_mode_change_recomputes_preview_and_cancel_is_read_only(self):
        import app
        before = self.state()
        with patch.object(app, 'DECK_REPO_PATH', str(self.path.parent)), patch.object(app, 'ctx', SimpleNamespace(triggered_id='branch-operation')):
            result = app.manage_merge_dialog(1, 0, 'feat2', self.main, self.path.name, None, 'replace', True)
        self.assertEqual(result[1]['mode'], 'replace')
        self.assertFalse(result[3])
        self.assertEqual(result[4], 'Confirm Replacement')
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='cancel-merge-btn')):
            result = app.manage_merge_dialog(1, 1, 'feat2', self.main, self.path.name, None, 'replace', True)
        self.assertFalse(result[0])
        self.assertEqual(self.state(), before)

    def test_confirmation_rejects_mode_changed_since_preview(self):
        import inspect
        import app
        args = {name: None for name in inspect.signature(app.run_git_action).parameters}
        args.update(deck=self.path.name, source='feat2', target=self.main,
                    preview={'mode': 'merge'}, operation='replace')
        before = self.state()
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='merge-confirm-btn')), patch.object(gm, 'replace_target_deck') as replace, patch.object(gm, 'merge_branches') as merge:
            result = app.run_git_action(**args)
        self.assertFalse(result[0]['success'])
        replace.assert_not_called()
        merge.assert_not_called()
        self.assertEqual(self.state(), before)


if __name__ == '__main__':
    unittest.main()
