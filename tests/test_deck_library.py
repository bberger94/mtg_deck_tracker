import tempfile
import unittest
import base64
import uuid
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from unittest.mock import patch
from dash import no_update
import git
import app
from services import deck_manager
from components import layout


class DeckLibraryTest(unittest.TestCase):
    def setUp(self):
        lookup = patch.object(deck_manager.scryfall_cache, 'get_tcgplayer_product',
                              return_value={'exact': False, 'product_id': None, 'url': ''})
        lookup.start()
        self.addCleanup(lookup.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.deck = self.root / 'alpha'
        self.deck.mkdir()
        (self.deck / 'deck.txt').write_text('1 Commander (TST) 1\n4 Forest (TST) 2\nSIDEBOARD:\n2 Side Card (TST) 3\n')
        (self.deck / 'meta.json').write_text('{"name":"Alpha Deck"}')
        self.repo = git.Repo.init(self.deck)
        with self.repo.config_writer() as config:
            config.set_value('user', 'name', 'Test')
            config.set_value('user', 'email', 'test@example.com')
        self.repo.git.add(A=True)
        self.repo.index.commit('Initial deck')
        patcher = patch.object(deck_manager, 'DECK_REPO_PATH', self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_library_reads_local_metadata_counts_and_git_without_api_requests(self):
        with patch.object(deck_manager.scryfall_cache, 'load_cache', return_value={'tst_1': {'image_uri': 'cached-image'}}), patch.object(deck_manager.scryfall_cache, 'get_card_info') as card_lookup:
            catalog = deck_manager.get_deck_catalog()
        card_lookup.assert_not_called()
        self.assertEqual(catalog[0]['id'], deck_manager.get_deck_id('alpha'))
        self.assertEqual(len(catalog[0]['id']), 22)
        self.assertFalse(self.repo.is_dirty(untracked_files=True))
        self.assertEqual(catalog[0]['name'], 'Alpha Deck')
        self.assertEqual(catalog[0]['commander'], 'Commander')
        self.assertEqual(catalog[0]['count'], 5)
        self.assertEqual(catalog[0]['image'], 'cached-image')
        self.assertEqual(catalog[0]['branch'], self.repo.active_branch.name)
        self.assertFalse(catalog[0]['dirty'])

    def test_mass_entry_url_contains_mainboard_and_sideboard_card_names(self):
        url = deck_manager.build_mass_entry_url('alpha')
        parsed = urlparse(url)
        self.assertEqual(parsed.scheme, 'https')
        self.assertEqual(parsed.netloc, 'www.tcgplayer.com')
        self.assertEqual(parsed.path, '/massentry')
        params = parse_qs(parsed.query)
        self.assertEqual(params['productline'], ['Magic'])
        self.assertEqual(params['c'], [
            '1 Commander [TST] 1||4 Forest [TST] 2||2 Side Card [TST] 3'
        ])

    def test_deck_shopping_uses_product_ids_for_both_sections(self):
        with patch.object(deck_manager.scryfall_cache, 'get_tcgplayer_product', side_effect=[
                {'exact': True, 'product_id': 101},
                {'exact': True, 'product_id': 202},
                {'exact': True, 'product_id': 303}]):
            url = deck_manager.build_mass_entry_url('alpha')
        params = parse_qs(urlparse(url).query)
        self.assertEqual(params['productline'], ['Magic'])
        self.assertEqual(params['c'], ['1-101||4-202||2-303'])

    def test_uncommitted_shopping_counts_staged_and_unstaged_additions(self):
        file = self.deck / 'deck.txt'
        file.write_text('1 Commander (TST) 1\n5 Forest (TST) 2\nSIDEBOARD:\n2 Side Card (TST) 3\n')
        self.repo.index.add(['deck.txt'])
        file.write_text('1 Commander (TST) 1\n7 Forest (TST) 2\nSIDEBOARD:\n1 Side Card (TST) 3\n2 New Card (NEW) 12\n')
        before = self.repo.git.status('--porcelain')
        url = deck_manager.build_uncommitted_mass_entry_url('alpha')
        self.assertEqual(parse_qs(urlparse(url).query)['c'], ['3 Forest [TST] 2||2 New Card [NEW] 12'])
        self.assertEqual(self.repo.git.status('--porcelain'), before)
        self.repo.git.add(A=True)
        self.repo.index.commit('Commit additions')
        self.assertIsNone(deck_manager.build_uncommitted_mass_entry_url('alpha'))

    def test_uncommitted_shopping_ignores_section_moves_and_detects_printing_swaps(self):
        file = self.deck / 'deck.txt'
        file.write_text('1 Commander (TST) 1\nSIDEBOARD:\n4 Forest (TST) 2\n2 Side Card (TST) 3\n')
        self.assertIsNone(deck_manager.build_uncommitted_mass_entry_url('alpha'))
        file.write_text(file.read_text().replace('4 Forest (TST) 2', '4 Forest (NEW) 9'))
        with patch.object(deck_manager.scryfall_cache, 'get_tcgplayer_product',
                          return_value={'exact': True, 'product_id': 999}):
            url = deck_manager.build_uncommitted_mass_entry_url('alpha')
        self.assertEqual(parse_qs(urlparse(url).query)['c'], ['4-999'])

    def test_uncommitted_shopping_uses_current_branch_head(self):
        self.repo.git.checkout('-b', 'feature-shopping')
        file = self.deck / 'deck.txt'
        file.write_text(file.read_text().replace('4 Forest', '5 Forest'))
        self.repo.git.add(A=True)
        self.repo.index.commit('Feature baseline')
        file.write_text(file.read_text().replace('5 Forest', '6 Forest'))
        url = deck_manager.build_uncommitted_mass_entry_url('alpha')
        self.assertEqual(parse_qs(urlparse(url).query)['c'], ['1 Forest [TST] 2'])

    def test_mass_entry_url_uses_front_face_for_double_faced_cards(self):
        (self.deck / 'deck.txt').write_text(
            '2 Darkbore Pathway / Slitherbore Pathway (TST) 1\n'
            '1 Valentin, Dean of the Vein // Lisette, Dean of the Root (TST) 2\n'
        )
        params = parse_qs(urlparse(deck_manager.build_mass_entry_url('alpha')).query)
        self.assertEqual(params['c'], [
            '2 Darkbore Pathway [TST] 1||1 Valentin, Dean of the Vein [TST] 2'
        ])

    def test_reading_dirty_deck_preserves_edits_and_reports_current_count(self):
        self.repo.git.status('--porcelain')
        content = '1 Commander (TST) 1\n5 Forest (TST) 2\n'
        (self.deck / 'deck.txt').write_text(content)
        catalog = deck_manager.get_deck_catalog()
        self.assertTrue(catalog[0]['dirty'])
        self.assertEqual(catalog[0]['count'], 6)
        self.assertEqual((self.deck / 'deck.txt').read_text(), content)

    def test_missing_metadata_empty_deck_and_non_git_directories(self):
        other = self.root / 'empty-deck'
        other.mkdir()
        (other / 'deck.txt').write_text('')
        (self.deck / 'meta.json').write_text('invalid JSON')
        decks = {d['slug']: d for d in deck_manager.get_deck_catalog()}
        self.assertEqual(decks['alpha']['name'], 'alpha')
        self.assertEqual(decks['empty-deck']['count'], 0)
        self.assertEqual(decks['empty-deck']['commander'], 'Commander not set')
        self.assertIsNone(decks['empty-deck']['branch'])

    def test_routes_validate_existing_decks_and_support_encoded_names(self):
        with patch.object(deck_manager, 'get_available_decks', return_value=['alpha', 'deck with spaces']):
            self.assertEqual(app.select_deck_route('/deck/alpha'), 'alpha')
            self.assertEqual(app.select_deck_route('/deck/deck%20with%20spaces'), 'deck with spaces')
            for route in ['/', '/deck/missing', '/deck/..%2Fsecret', '/unknown']:
                self.assertIsNone(app.select_deck_route(route))
        deck_id = '4da6de61-242f-405c-a684-60e641c0f69d'
        with patch.object(deck_manager, 'get_deck_slug_for_id', return_value='alpha') as lookup:
            self.assertEqual(app.select_deck_route(f'/decks/{deck_id}'), 'alpha')
            lookup.assert_called_once_with(deck_id)
        compact_id = deck_manager.get_deck_id('alpha')
        self.assertEqual(app.select_deck_route(f'/decks/{compact_id}'), 'alpha')
        legacy_id = str(uuid.UUID(bytes=base64.urlsafe_b64decode(compact_id + '==')))
        self.assertEqual(app.select_deck_route(f'/decks/{legacy_id}'), 'alpha')

    def test_home_editor_and_invalid_route_visibility(self):
        catalog = deck_manager.get_deck_catalog()
        home = app.render_deck_page(catalog, '', 'recent', '/')
        self.assertEqual(home[:4], (False, True, True, True))
        editor = app.render_deck_page(catalog, '', 'recent', '/deck/alpha')
        self.assertEqual(editor[:5], (True, False, False, False, 'Alpha Deck'))
        self.assertTrue(editor[-2].startswith('https://www.tcgplayer.com/massentry?'))
        self.assertFalse(editor[-1])
        invalid = app.render_deck_page(catalog, '', 'recent', '/deck/missing')
        self.assertIn('not found', invalid[-4])
        self.assertEqual(invalid[-2], '#')
        self.assertTrue(invalid[-1])
        self.assertFalse(invalid[-3])
        self.assertIn('No decks yet', layout.build_deck_library([]).children[0].children)

    def test_successful_creation_opens_new_deck_and_failures_preserve_route(self):
        deck_id = 'a' * 22
        with patch.object(deck_manager, 'create_new_deck', return_value=(True, 'Created')), patch.object(deck_manager, 'get_deck_id', return_value=deck_id):
            path, notice = app.create_deck_callback(1, 'My New Deck', 'Commander')
        self.assertEqual(path, f'/decks/{deck_id}')
        self.assertTrue(notice['success'])
        with patch.object(deck_manager, 'create_new_deck', return_value=(False, 'Already exists')):
            path, notice = app.create_deck_callback(1, 'My New Deck', 'Commander')
        self.assertIs(path, no_update)
        self.assertFalse(notice['success'])
        self.assertIs(app.create_deck_callback(1, '', 'Commander')[0], no_update)

    def test_catalog_exposes_branch_commit_and_uncommitted_card_changes(self):
        (self.deck / 'deck.txt').write_text('1 Commander (TST) 1\n2 Forest (TST) 2\n1 New Card (TST) 9\n')
        deck = deck_manager.get_deck_catalog()[0]
        self.assertEqual((deck['added'], deck['removed']), (1, 2))
        self.assertEqual(deck['branch_count'], 1)
        self.assertEqual(deck['latest_commit'], 'Initial deck')
        self.assertTrue(deck['committed_at'])

    def test_library_filter_and_sort(self):
        first = dict(deck_manager.get_deck_catalog()[0], id='id-a', slug='a', name='Alpha', count=5, updated_at=1)
        second = dict(first, id='id-b', slug='b', name='Beta', commander='Another Commander', count=9, updated_at=2)
        result = app.render_deck_page([first, second], 'another', 'name', '/')
        self.assertEqual(result[6], '1 of 2 decks')
        self.assertEqual(len(result[5].children), 1)
        result = app.render_deck_page([first, second], '', 'recent', '/')
        self.assertEqual(result[5].children[0].children.href, '/decks/id-b')
        result = app.render_deck_page([first, second], 'not found', 'recent', '/')
        self.assertEqual(result[5].children[0].children, 'No matching decks')

    def test_navigation_clears_old_status_messages(self):
        from types import SimpleNamespace
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='page-url')):
            result = app.render_status(None, None, app.make_notice('Deleted branch'), None, None, None, None, 0, '/')
        self.assertEqual(result, (no_update, no_update, True))
    def test_navigation_wins_over_simultaneous_old_message(self):
        from types import SimpleNamespace
        context = SimpleNamespace(triggered_id='new-deck-result', triggered_prop_ids={
            'page-url.pathname': 'page-url', 'new-deck-result.data': 'new-deck-result'})
        with patch.object(app, 'ctx', context):
            result = app.render_status(None, None, None, app.make_notice('Created deck'), None, None, None, 0, '/deck/alpha')
        self.assertTrue(result[2])



if __name__ == '__main__':
    unittest.main()
