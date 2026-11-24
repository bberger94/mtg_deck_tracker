import unittest
from unittest.mock import patch
from types import SimpleNamespace
from dash import no_update
import app
from services import deck_manager


class UIWorkflowTest(unittest.TestCase):
    def test_search_uses_first_result_unless_an_exact_result_is_selected(self):
        suggestions = ['Added Card', 'Other Search Card']
        with patch.object(deck_manager, 'get_card_autocomplete', return_value=suggestions), patch.object(deck_manager, 'bulk_add_cards', return_value=(True, 'added')) as add:
            deck_manager.add_card_from_search('deck.txt', 'Add')
            add.assert_called_with('deck.txt', '1 Added Card')
            deck_manager.add_card_from_search('deck.txt', 'other search card')
            add.assert_called_with('deck.txt', '1 Other Search Card')

    def test_empty_search_results_do_not_mutate_deck(self):
        with patch.object(deck_manager, 'get_card_autocomplete', return_value=[]), patch.object(deck_manager, 'bulk_add_cards') as add:
            self.assertFalse(deck_manager.add_card_from_search('deck.txt', 'missing')[0])
            self.assertFalse(deck_manager.add_card_from_search('deck.txt', ' ')[0])
            add.assert_not_called()

    def test_merge_source_defaults_to_current_and_target_starts_empty(self):
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='deck-selector')), patch.object(app.git_manager, 'get_branches', return_value=['main', 'feature']), patch.object(app.git_manager, 'get_active_branch', return_value='main'):
            options, source, targets, target = app.update_merge_branches('deck', None, None, 'feature', 'feature')
        self.assertEqual(options, [{'label': 'main', 'value': 'main'}, {'label': 'feature', 'value': 'feature'}])
        self.assertEqual(source, 'main')
        self.assertEqual(targets, [{'label': 'feature', 'value': 'feature'}])
        self.assertIsNone(target)

    def test_branch_change_resets_merge_target(self):
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='branch-result')), patch.object(app.git_manager, 'get_branches', return_value=['main', 'feature']), patch.object(app.git_manager, 'get_active_branch', return_value='feature'):
            result = app.update_merge_branches('deck', {'notify': True}, None, 'main', 'feature')
        self.assertEqual(result[1], 'feature')
        self.assertIsNone(result[3])

    def test_source_can_be_changed_without_being_reset_to_current(self):
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='merge-source-selector')), patch.object(app.git_manager, 'get_branches', return_value=['main', 'feature']), patch.object(app.git_manager, 'get_active_branch', return_value='main'):
            options, source, targets, target = app.update_merge_branches('deck', None, None, 'feature', 'main')
        self.assertEqual(source, no_update)
        self.assertEqual(target, no_update)
        self.assertEqual(targets, [{'label': 'main', 'value': 'main'}])
        self.assertEqual(len(options), 2)

    def test_status_dismisses_reopens_and_ignores_background_refresh(self):
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='git-action-refresh')):
            result = app.render_status(None, None, app.make_notice('Deleted branch', True), None, None, None, None, 0)
        self.assertEqual(result, ('Deleted branch', 'status-banner status-success', False))
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='dismiss-status-btn')):
            self.assertEqual(app.render_status(None, None, None, None, None, None, None, 1), (no_update, no_update, True))
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='branch-result')):
            self.assertEqual(app.render_status(app.make_notice('Deck loaded', notify=False), None, None, None, None, None, None, 1), (no_update,) * 3)
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='deck-action-result')):
            result = app.render_status(None, app.make_notice('Deck sorted by name.'), None, None, None, None, None, 1)
        self.assertEqual(result, ('Deck sorted by name.', 'status-banner status-success', False))

    def test_failed_git_action_uses_shared_warning_bar(self):
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='git-action-refresh')):
            result = app.render_status(None, None, app.make_notice('Commit changes before reverting.', False), None, None, None, None, 0)
        self.assertEqual(result, ('Commit changes before reverting.', 'status-banner status-warning', False))

    def test_valid_replacement_preview_clears_previous_merge_warning(self):
        preview = {'ok': True, 'mode': 'replace', 'can_replace': True,
                   'added': 5, 'removed': 1, 'message': 'Replace target deck'}
        with patch.object(app, 'ctx', SimpleNamespace(triggered_id='merge-preview-data')):
            result = app.render_status(None, None, None, None, None, preview, None, 0)
        self.assertEqual(result, ('Replacement preview: +5 added, -1 removed.', 'status-banner status-success', False))

    def test_history_modal_opens_closes_and_resets_on_deck_change(self):
        for trigger, expected in [('open-history-btn', True), ('close-history-btn', False), ('deck-selector', False)]:
            with self.subTest(trigger=trigger), patch.object(app, 'ctx', SimpleNamespace(triggered_id=trigger)):
                self.assertEqual(app.toggle_history(1, 1, 'deck'), expected)


if __name__ == '__main__':
    unittest.main()
