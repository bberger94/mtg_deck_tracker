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

    def test_main_is_protected_when_another_branch_is_active(self):
        if 'main' not in self.repo.heads:
            self.repo.create_head('main')
        self.repo.git.checkout('-b', 'feature')
        before = self.repo.heads.main.commit.hexsha
        success, message = gm.delete_branch(self.path, 'main')
        self.assertFalse(success)
        self.assertIn('main', message)
        self.assertEqual(self.repo.heads.main.commit.hexsha, before)
        self.assertEqual(self.repo.active_branch.name, 'feature')

    def test_main_is_listed_before_alphabetically_earlier_branches(self):
        if 'main' not in self.repo.heads:
            self.repo.create_head('main')
        self.repo.create_head('aaa-feature')
        self.repo.create_head('zzz-feature')
        branches = gm.get_branches(self.path)
        self.assertEqual(branches[0], 'main')
        self.assertEqual(branches[1:], sorted(branches[1:]))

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

    def test_commit_graph_includes_divergence_and_merge(self):
        from components.git_graph import build_commit_graph
        from urllib.parse import unquote
        import xml.etree.ElementTree as ET
        active = self.repo.active_branch.name
        self.repo.git.checkout('-b', 'feature')
        feature = Path(self.path, 'feature.txt')
        feature.write_text('feature')
        self.repo.index.add(['feature.txt'])
        feature_commit = self.repo.index.commit('Add feature')
        self.repo.git.checkout(active)
        self.commit('main change\n')
        # Feature must appear even before it is merged into HEAD.
        self.assertIn(feature_commit.hexsha, [c['sha'] for c in gm.get_commit_graph(self.path)])
        self.repo.git.merge('--no-ff', 'feature', '-m', 'Merge feature')
        graph = gm.get_commit_graph(self.path)
        self.assertTrue(graph[0]['is_head'])
        self.assertEqual(len(graph[0]['parents']), 2)
        self.assertIn(active, graph[0]['refs'])
        positions = {c['sha']: i for i, c in enumerate(graph)}
        for commit in graph:
            for parent in commit['parents']:
                self.assertGreater(positions[parent], positions[commit['sha']])
        diagram = build_commit_graph(graph)
        svg = ET.fromstring(unquote(diagram.children[0].src.split(',', 1)[1]))
        circles = svg.findall('{http://www.w3.org/2000/svg}circle')
        self.assertGreater(len({c.attrib['cx'] for c in circles}), 1)
        self.assertTrue(svg.findall('{http://www.w3.org/2000/svg}path'))
        self.repo.git.checkout('--detach', self.repo.head.commit.hexsha)
        self.assertTrue(gm.get_commit_graph(self.path)[0]['is_head'])

    def test_empty_commit_graph(self):
        from components.git_graph import build_commit_graph
        with tempfile.TemporaryDirectory() as path:
            git.Repo.init(path)
            self.assertEqual(gm.get_commit_graph(path), [])
        self.assertIn('No commits', build_commit_graph([]).children)

    def test_switch_blocks_staged_and_unstaged_changes(self):
        active = self.repo.active_branch.name
        self.repo.create_head('other')
        for staged in (False, True):
            with self.subTest(staged=staged):
                self.commit('baseline\n')
                self.deck.write_text('unsaved edit\n')
                if staged:
                    self.repo.index.add(['deck.txt'])
                self.assertIn('Warning', gm.checkout_branch(self.path, 'other'))
                self.assertEqual(self.repo.active_branch.name, active)
                self.assertEqual(self.deck.read_text(), 'unsaved edit\n')

    def test_switch_blocks_untracked_files_and_selector_stays_on_active_branch(self):
        import app
        from unittest.mock import patch
        from types import SimpleNamespace
        active = self.repo.active_branch.name
        self.repo.create_head('other')
        notes = Path(self.path, 'notes.txt')
        notes.write_text('unsaved notes')
        with patch.object(app, 'DECK_REPO_PATH', str(Path(self.path).parent)), patch.object(
                app, 'ctx', SimpleNamespace(triggered_id='branch-selector')):
            result = app.manage_branches(Path(self.path).name, 0, 'other', None, '')
        self.assertEqual(result[1], active)
        self.assertIn('Warning', result[4]['message'])
        self.assertEqual(self.repo.active_branch.name, active)
        self.assertEqual(notes.read_text(), 'unsaved notes')
        self.assertIn('On branch', gm.checkout_branch(self.path, active))

    def test_clean_selector_switches_to_requested_branch(self):
        import app
        from unittest.mock import patch
        from types import SimpleNamespace
        self.repo.create_head('other')
        with patch.object(app, 'DECK_REPO_PATH', str(Path(self.path).parent)), patch.object(
                app, 'ctx', SimpleNamespace(triggered_id='branch-selector')):
            result = app.manage_branches(Path(self.path).name, 0, 'other', None, '')
        self.assertEqual(result[1], 'other')
        self.assertEqual(self.repo.active_branch.name, 'other')
        self.assertIn('Checked out', result[4]['message'])


if __name__ == '__main__':
    unittest.main()
