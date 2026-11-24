import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import git
from services import deck_manager
from components import layout

COMMANDER = '1 Commander (TST) 1\n'
FOREST = '4 Forest (TST) 2\n'
SPELL = '1 Spell (TST) 3\n'


class DeckChangesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name, 'deck.txt')
        self.repo = git.Repo.init(self.tmp.name)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.path.write_text(COMMANDER + FOREST + SPELL)
        self.repo.index.add(['deck.txt'])
        self.repo.index.commit('Initial deck')
        mock = patch.object(deck_manager.scryfall_cache, 'get_card_info', return_value={
            'type_line': 'Creature', 'image_uri': '', 'cmc': 0,
        })
        mock.start()
        self.addCleanup(mock.stop)

    def rows(self):
        return [card for cards in deck_manager.get_grouped_deck_data(str(self.path)).values() for card in cards]

    def test_add_delete_and_quantity_change(self):
        self.path.write_text(COMMANDER + '2 Forest (TST) 2\n1 New Card (TST) 4\n')
        rows = self.rows()
        deleted = {r['name']: r['qty'] for r in rows if r['change'] == 'deleted'}
        self.assertEqual(deleted, {'Forest': 2, 'Spell': 1})
        self.assertEqual([r['name'] for r in rows if r['change'] == 'added'], ['New Card'])
        self.assertEqual(sum(r['qty'] for r in rows if r['change'] != 'deleted'), 4)
        columns = layout.build_deck_columns(deck_manager.get_grouped_deck_data(str(self.path)))
        rendered_rows = [row for column in columns for row in column.children[1].children]
        for row in rendered_rows:
            if 'card-deleted' in row.className:
                self.assertFalse(any(getattr(c, 'className', '') == 'delete-btn' for c in row.children))

    def test_staged_changes_still_highlight_until_commit(self):
        self.path.write_text(COMMANDER + '6 Forest (TST) 2\n' + SPELL)
        self.repo.index.add(['deck.txt'])
        forest = next(r for r in self.rows() if r['name'] == 'Forest')
        self.assertEqual((forest['change'], forest['added_qty']), ('added', 2))
        self.repo.index.commit('Add two copies')
        self.assertTrue(all(not r['change'] for r in self.rows()))

    def test_commander_replacement_and_clear(self):
        self.path.write_text('1 New Commander (TST) 4\n' + FOREST + SPELL)
        commanders = deck_manager.get_grouped_deck_data(str(self.path))['Commander']
        self.assertEqual([(r['name'], r['change']) for r in commanders],
                         [('New Commander', 'added'), ('Commander', 'deleted')])
        self.path.write_text('')
        self.assertTrue(all(r['change'] == 'deleted' for r in self.rows()))
        self.assertEqual(sum(r['qty'] for r in self.rows()), 6)

    def test_sideboard_and_reordered_mainboard_do_not_create_changes(self):
        self.path.write_text(COMMANDER + SPELL + FOREST + 'SIDEBOARD:\n1 Side Card (TST) 5\n')
        self.assertTrue(all(not r['change'] for r in self.rows()))

    def test_branch_specific_baseline(self):
        original = self.repo.active_branch.name
        self.repo.git.checkout('-b', 'experiment')
        self.path.write_text(COMMANDER + FOREST)
        self.repo.index.add(['deck.txt'])
        self.repo.index.commit('Remove spell')
        self.assertTrue(all(not r['change'] for r in self.rows()))
        self.repo.git.checkout(original)
        self.assertEqual(len(self.rows()), 3)
        self.assertTrue(all(not r['change'] for r in self.rows()))


if __name__ == '__main__':
    unittest.main()
