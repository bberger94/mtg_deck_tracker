import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import git
from services import git_manager as gm


class MergeWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.repo = git.Repo.init(self.path)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.deck = self.path / 'deck.txt'
        self.base = '1 Commander (TST) 1\n' + ''.join(f'1 Card {letter} (TST) {i+2}\n' for i, letter in enumerate('ABCDEFGHIJKL'))
        self.deck.write_text(self.base)
        self.repo.index.add(['deck.txt'])
        self.repo.index.commit('Initial deck')
        self.target = self.repo.active_branch.name
        self.repo.git.checkout('-b', 'source')
        self.source_text = self.base.replace('1 Card B (TST) 3', '2 Added Card (TST) 99')
        self.save(self.source_text, 'Source edits')
        self.repo.git.checkout(self.target)
        self.target_text = self.base.replace('1 Card K (TST) 12', '4 Card K (TST) 12')
        self.save(self.target_text, 'Target edits')

    def save(self, text, message):
        self.deck.write_text(text)
        self.repo.index.add(['deck.txt'])
        return self.repo.index.commit(message)

    def state(self):
        return (self.repo.active_branch.name, self.deck.read_text(),
                self.repo.git.status('--porcelain'),
                {b.name: b.commit.hexsha for b in self.repo.branches})

    def test_preview_matches_three_way_result_without_mutation(self):
        before = self.state()
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        self.assertTrue(preview.get('can_merge'), preview)
        self.assertEqual((preview['added'], preview['removed']), (2, 1))
        self.assertEqual({c['name'] for c in preview['changes']}, {'Added Card', 'Card B'})
        self.assertEqual(self.state(), before)
        self.assertEqual(preview['files'], ['deck.txt'])

    def test_confirm_merges_into_selected_target_and_switches_to_it(self):
        self.repo.git.checkout('-b', 'viewing')
        before = {b.name: b.commit.hexsha for b in self.repo.branches}
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        success, message = gm.merge_branches(str(self.path), 'source', self.target, preview)
        self.assertTrue(success, message)
        self.assertEqual(self.repo.active_branch.name, self.target)
        self.assertEqual(self.repo.head.commit.tree.hexsha, preview['tree_sha'])
        self.assertEqual(self.repo.heads['source'].commit.hexsha, before['source'])
        self.assertEqual(self.repo.heads['viewing'].commit.hexsha, before['viewing'])
        self.assertIn('2 Added Card', self.deck.read_text())
        self.assertIn('4 Card K', self.deck.read_text())
        self.assertFalse(self.repo.is_dirty())

    def test_conflicts_block_confirmation_without_changing_worktree(self):
        self.save(self.target_text.replace('1 Card B (TST) 3', '1 Conflicting Card (TST) 77'), 'Conflict')
        before = self.state()
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        self.assertFalse(preview['ok'])
        self.assertIn('conflict', preview['message'].lower())
        self.assertFalse(gm.merge_branches(str(self.path), 'source', self.target, preview)[0])
        self.assertEqual(self.state(), before)
        self.assertFalse((Path(self.repo.git_dir) / 'MERGE_HEAD').exists())

    def test_stale_preview_is_rejected(self):
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        self.repo.git.checkout('source')
        self.save(self.source_text + '1 Later Card (TST) 100\n', 'Later source edits')
        self.repo.git.checkout(self.target)
        before = self.state()
        success, message = gm.merge_branches(str(self.path), 'source', self.target, preview)
        self.assertFalse(success)
        self.assertIn('changed since', message)
        self.assertEqual(self.state(), before)

    def test_dirty_worktree_is_preserved(self):
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        self.deck.write_text(self.target_text + '1 Uncommitted (TST) 88\n')
        before = self.state()
        self.assertFalse(gm.preview_merge(str(self.path), 'source', self.target)['can_merge'])
        self.assertFalse(gm.merge_branches(str(self.path), 'source', self.target, preview)[0])
        self.assertEqual(self.state(), before)

    def test_cancel_and_invalid_selections(self):
        import app
        before = self.state()
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='cancel-merge-btn')):
            result = app.manage_merge_dialog(1, 1, 'source', self.target, 'deck', None, 'merge', True)
        self.assertFalse(result[0])
        self.assertIsNone(result[1])
        self.assertEqual(self.state(), before)
        self.assertFalse(gm.preview_merge(str(self.path), 'source', 'missing')['ok'])
        self.assertFalse(gm.preview_merge(str(self.path), 'source', 'source')['ok'])

    def test_already_merged_is_disabled(self):
        preview = gm.preview_merge(str(self.path), 'source', self.target)
        self.assertTrue(gm.merge_branches(str(self.path), 'source', self.target, preview)[0])
        self.assertFalse(gm.preview_merge(str(self.path), 'source', self.target)['can_merge'])

    def test_sidebar_selection_does_not_open_modal_or_preview(self):
        import app
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='merge-source-selector')), patch.object(gm, 'preview_merge') as preview:
            result = app.manage_merge_dialog(0, 0, 'source', self.target, 'deck', None, 'merge', False)
        self.assertFalse(result[0])
        preview.assert_not_called()

    def test_preview_uses_branches_selected_in_sidebar(self):
        import app
        with patch.object(app, 'DECK_REPO_PATH', str(self.path.parent)), patch.object(app, 'ctx', SimpleNamespace(triggered_id='open-merge-modal-btn')):
            result = app.manage_merge_dialog(1, 0, self.target, 'source', self.path.name, None, 'merge', False)
        self.assertTrue(result[0])
        self.assertEqual(result[1]['source'], self.target)
        self.assertEqual(result[1]['target'], 'source')
        self.assertFalse(result[3])


if __name__ == '__main__':
    unittest.main()
