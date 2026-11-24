import tempfile
import unittest
from pathlib import Path
import git
from services import git_manager as gm


class GitActionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = self.tmp.name
        self.repo = git.Repo.init(self.path)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.deck = Path(self.path, 'deck.txt')
        self.deck.write_text('commander\n')
        self.repo.index.add(['deck.txt'])
        self.repo.index.commit('Initial deck')

    def commit(self, text):
        self.deck.write_text(text)
        self.repo.index.add(['deck.txt'])
        return self.repo.index.commit('Edit deck')

    def test_history_and_revert(self):
        change = self.commit('commander\ncard\n')
        graph, choices, diff = gm.get_history(self.path)
        self.assertIn('Edit deck', graph)
        self.assertEqual(choices[0]['value'], change.hexsha)
        self.assertIn('clean', diff)
        self.assertTrue(gm.revert_commit(self.path, change.hexsha)[0])
        self.assertEqual(self.deck.read_text(), 'commander\n')
        self.assertEqual(len(list(self.repo.iter_commits())), 3)

    def test_discard_staged_and_unstaged_preserves_untracked(self):
        self.commit('commander\ncard\n')
        self.deck.write_text('staged\n')
        self.repo.index.add(['deck.txt'])
        self.deck.write_text('unstaged\n')
        Path(self.path, 'notes.txt').write_text('keep')
        self.assertTrue(gm.discard_changes(self.path)[0])
        self.assertEqual(self.deck.read_text(), 'commander\ncard\n')
        self.assertTrue(Path(self.path, 'notes.txt').exists())
        self.assertFalse(self.repo.is_dirty())

    def test_delete_branch_guards(self):
        active = self.repo.active_branch.name
        self.assertFalse(gm.delete_branch(self.path, active)[0])
        self.repo.create_head('merged')
        self.assertTrue(gm.delete_branch(self.path, 'merged')[0])
        self.repo.git.checkout('-b', 'work')
        self.commit('new work\n')
        self.repo.git.checkout(active)
        self.assertTrue(gm.delete_branch(self.path, 'work')[0])
        self.assertNotIn('work', gm.get_branches(self.path))

    def test_dirty_branch_creation_and_revert_are_blocked(self):
        change = self.commit('new work\n')
        self.deck.write_text('unsaved\n')
        self.assertIn('Warning', gm.create_branch(self.path, 'other'))
        self.assertEqual(self.deck.read_text(), 'unsaved\n')
        self.assertNotIn('other', gm.get_branches(self.path))
        self.assertFalse(gm.revert_commit(self.path, change.hexsha)[0])

    def test_conflicting_revert_aborts(self):
        change = self.commit('first change\n')
        self.commit('second change\n')
        self.assertFalse(gm.revert_commit(self.path, change.hexsha)[0])
        self.assertEqual(self.deck.read_text(), 'second change\n')
        self.assertFalse(self.repo.is_dirty())


if __name__ == '__main__':
    unittest.main()
