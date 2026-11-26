import os
import sys
import json
import uuid
from urllib.parse import unquote
import dash
from dash import Input, Output, State, ctx, html, ALL, no_update
import dash_bootstrap_components as dbc

from config import DEBUG_MODE, DECK_REPO_PATH, PORT
from services import deck_manager, git_manager
from components import layout
from components.git_graph import build_commit_graph

# Initialize Dash with a clean Bootstrap theme (LUX)
app = dash.Dash(__name__, external_stylesheets=[] if getattr(sys, 'frozen', False) else [dbc.themes.LUX])

# The library is the entry point; no deck is selected until a deck route opens.
app.layout = layout.build_app_layout(deck_manager.get_deck_catalog())

@app.callback(
    Output('current-deck-branch', 'children'),
    Output('current-deck-branch', 'hidden'),
    Input('selected-deck', 'data'),
    Input('branch-result', 'data'),
    Input('git-action-refresh', 'data'),
)
def refresh_current_branch(selected_deck, branch_result, action_refresh):
    if not selected_deck:
        return '', True
    branch = git_manager.get_active_branch(os.path.join(DECK_REPO_PATH, selected_deck))
    return branch, False


@app.callback(
    Output('shop-uncommitted-link', 'href'),
    Output('shop-uncommitted-link', 'aria-disabled'),
    Output('shop-uncommitted-link', 'tabIndex'),
    Input('deck-display', 'children'),
    Input('selected-deck', 'data'),
)
def refresh_uncommitted_shopping(deck_display, selected_deck):
    if not selected_deck:
        return None, 'true', -1
    try:
        url = deck_manager.build_uncommitted_mass_entry_url(selected_deck)
    except OSError:
        return None, 'true', -1
    return url, 'false' if url else 'true', 0 if url else -1


@app.callback(
    Output('plaintext-modal', 'is_open'),
    Output('plaintext-deck', 'value'),
    Output('copy-plaintext', 'content'),
    Output('plaintext-error', 'children'),
    Input('open-plaintext-btn', 'n_clicks'),
    Input('close-plaintext-btn', 'n_clicks'),
    Input('selected-deck', 'data'),
    Input('deck-display', 'children'),
    State('plaintext-modal', 'is_open'),
)
def show_plaintext_deck(open_clicks, close_clicks, selected_deck, deck_display, is_open):
    if not selected_deck or ctx.triggered_id in ('close-plaintext-btn', 'selected-deck'):
        return False, '', '', ''
    if ctx.triggered_id != 'open-plaintext-btn' and not is_open:
        return False, '', '', ''
    try:
        with open(os.path.join(DECK_REPO_PATH, selected_deck, 'deck.txt'), encoding='utf-8') as file:
            text = file.read()
        return True, text, text, ''
    except OSError:
        return True, '', '', 'Unable to read this decklist.'


def make_notice(message, success=None, notify=True):
    return {'message': message, 'success': success, 'notify': notify, 'token': uuid.uuid4().hex}


# --- Callbacks ---
@app.callback(
    [Output('branch-selector', 'options'),
     Output('branch-selector', 'value'),
     Output('new-branch-input', 'value'),
     Output('create-branch-container', 'className'),
     Output('branch-result', 'data')],
    [Input('selected-deck', 'data'),
     Input('create-branch-btn', 'n_clicks'),
     Input('branch-selector', 'value'),
     Input('git-action-refresh', 'data')],
    [State('new-branch-input', 'value')]
)
def manage_branches(selected_deck, create_clicks, selected_branch, action_refresh, new_branch_name):
    if not selected_deck:
        return [], None, "", 'd-none', None

    deck_path = os.path.join(DECK_REPO_PATH, selected_deck)
    triggered = ctx.triggered_id

    container_class = 'mb-4 d-none'
    message = 'Deck loaded.'

    # Process Creation first so the new branch appears in our branches list
    if triggered == 'create-branch-btn' and new_branch_name:
        message = git_manager.create_branch(deck_path, new_branch_name)
        selected_branch = git_manager.get_active_branch(deck_path)

    if triggered == 'branch-selector' and selected_branch and selected_branch != '_create_new_':
        message = git_manager.checkout_branch(deck_path, selected_branch)

    branches = git_manager.get_branches(deck_path)
    active_branch = git_manager.get_active_branch(deck_path)

    # Always reflect the actual checkout, including when a switch was blocked.
    if triggered == 'branch-selector':
        if selected_branch == '_create_new_':
            container_class = 'mb-4 d-flex'
            val = '_create_new_'
        else:
            val = active_branch
    elif triggered == 'create-branch-btn' and new_branch_name:
        val = active_branch
    else:
        # Initial load or changing to a completely different deck
        val = active_branch if active_branch in branches else (branches[0] if branches else None)

    # Main selector options
    options = [{'label': b, 'value': b} for b in branches]
    options.append({'label': '+ Create New Branch', 'value': '_create_new_'})

    reset_new_branch = "" if triggered == 'create-branch-btn' else (new_branch_name or "")

    notify = triggered == 'create-branch-btn' or (triggered == 'branch-selector' and selected_branch != '_create_new_')
    return options, val, reset_new_branch, container_class, make_notice(message, notify=notify)

@app.callback(
    [Output('deck-action-result', 'data'),
     Output('deck-display', 'children'),
     Output('fixed-preview-img', 'src'),
     Output('commit-msg-input', 'value'),
     Output('bulk-add-textarea', 'value'),
     Output('set-cmdr-input', 'value'),
     Output('add-card-input', 'value'),
     Output('deck-card-count', 'children'),
     Output('deck-added-count', 'children'),
     Output('deck-removed-count', 'children')],
    [Input('branch-selector', 'value'),
     Input('branch-result', 'data'),
     Input('git-action-refresh', 'data'),
     Input('commit-btn', 'n_clicks'),
     Input('bulk-add-submit-btn', 'n_clicks'),
     Input('menu-remove-all', 'n_clicks'),
     Input('submit-cmdr-btn', 'n_clicks'),
     Input('add-card-btn', 'n_clicks'),  # <-- Added Add Button Input
     Input({'type': 'delete-card-btn', 'index': ALL}, 'n_clicks'),
     Input({'type': 'restore-card-btn', 'index': ALL}, 'n_clicks'),
     Input('sort-selector', 'value'),
     Input('selected-deck', 'data')],
    [State('commit-msg-input', 'value'),
     State('bulk-add-textarea', 'value'),
     State('set-cmdr-input', 'value'),
     State('new-branch-input', 'value'),
     State('add-card-input', 'value')]   # <-- Added Search Bar State
)
def update_deck_and_commit(selected_branch, branch_result, action_refresh, commit_clicks, bulk_clicks, remove_all_clicks, cmdr_clicks, add_card_clicks, delete_clicks, restore_clicks, sort_by, selected_deck, commit_msg, bulk_add_text, change_cmdr_name, new_branch_name, add_card_name):
    if not selected_branch or not selected_deck:
        return no_update, [], "", "", "", "", "", 0, "+0", "-0"

    deck_path = os.path.join(DECK_REPO_PATH, selected_deck)
    deck_file_path = os.path.join(deck_path, "deck.txt")
    triggered_id = ctx.triggered_id
    msg = "Deck loaded."
    success = None

    # Route interactions
    if triggered_id in ('branch-selector', 'branch-result'):
        if selected_branch == '_create_new_':
            return dash.no_update
        msg = (branch_result or {}).get('message', 'Deck loaded.')
    elif triggered_id == 'commit-btn':
        msg = git_manager.commit_changes(deck_path, commit_msg or "Update deck via Dashboard")
    elif triggered_id == 'bulk-add-submit-btn' and bulk_add_text:
        success, msg = deck_manager.bulk_add_cards(deck_file_path, bulk_add_text)
    elif triggered_id == 'add-card-btn':
        success, msg = deck_manager.add_card_from_search(deck_file_path, add_card_name)
    elif triggered_id == 'menu-remove-all':
        success, msg = deck_manager.remove_all_cards(deck_file_path)
    elif triggered_id == 'submit-cmdr-btn':
        success, msg = deck_manager.change_commander(deck_file_path, change_cmdr_name)
    elif isinstance(triggered_id, dict) and triggered_id.get('type') == 'delete-card-btn':
        if not ctx.triggered[0].get('value'):
            return no_update
        card_to_delete = triggered_id.get('index')
        success, msg = deck_manager.remove_card_from_deck(deck_file_path, card_to_delete)
    elif isinstance(triggered_id, dict) and triggered_id.get('type') == 'restore-card-btn':
        if not ctx.triggered[0].get('value'):
            return no_update
        card_name, is_commander = json.loads(triggered_id['index'])
        success, msg = deck_manager.restore_deleted_card(deck_file_path, card_name, is_commander)
        if not success:
            msg = f"Warning: {msg}"
    elif triggered_id == 'sort-selector':
        msg = f"Deck sorted by {sort_by}."

    if not os.path.exists(deck_file_path):
        return make_notice(f"Error: {deck_file_path} not found.", False), [html.Div(f"Error: {deck_file_path} not found.")], "", "", "", "", "", 0, "+0", "-0"

    grouped_cards = deck_manager.get_grouped_deck_data(deck_file_path)
    columns = layout.build_deck_columns(grouped_cards, sort_by=sort_by)

    commander_src = ""
    if "Commander" in grouped_cards and grouped_cards["Commander"]:
        commander_src = next((c.get('image_uri', '') for c in grouped_cards['Commander'] if c.get('change') != 'deleted'), '')

    # Reset input fields only if they were just fired
    reset_commit = "" if triggered_id == 'commit-btn' else (commit_msg or "")
    reset_bulk = "" if triggered_id == 'bulk-add-submit-btn' else (bulk_add_text or "")
    reset_cmdr = "" if triggered_id == 'submit-cmdr-btn' else (change_cmdr_name or "")
    reset_add_card = "" if triggered_id == 'add-card-btn' else (add_card_name or "")

    card_count = sum(card['qty'] for cards in grouped_cards.values() for card in cards if card.get('change') != 'deleted')
    added_count = sum(c.get('added_qty', 0) for cards in grouped_cards.values() for c in cards if c.get('change') != 'deleted')
    removed_count = sum(c['qty'] for cards in grouped_cards.values() for c in cards if c.get('change') == 'deleted')
    notice = no_update if triggered_id in (None, 'selected-deck', 'branch-selector', 'branch-result', 'git-action-refresh') else make_notice(msg, success)
    return notice, columns, commander_src, reset_commit, reset_bulk, reset_cmdr, reset_add_card, card_count, f"+{added_count}", f"-{removed_count}"

@app.callback(
    Output("bulk-add-modal", "is_open"),
    [Input("open-bulk-add-modal-btn", "n_clicks"),
     Input("close-bulk-add-modal-btn", "n_clicks"),
     Input("bulk-add-submit-btn", "n_clicks"),
     Input("selected-deck", "data")],
    [State("bulk-add-modal", "is_open")],
)
def toggle_bulk_add_modal(open_clicks, close_clicks, submit_clicks, selected_deck, is_open):
    ctx_id = ctx.triggered_id
    if ctx_id == "selected-deck":
        return False
    if ctx_id in ["open-bulk-add-modal-btn", "close-bulk-add-modal-btn"]:
        return not is_open
    if ctx_id == "bulk-add-submit-btn" and submit_clicks:
        return False
    return is_open

@app.callback(
    Output('workspace', 'className'),
    Output('toggle-git-panel-btn', 'aria-label'),
    Output('toggle-git-panel-btn', 'title'),
    Output('toggle-git-panel-btn', 'aria-expanded'),
    Output('git-panel', 'aria-hidden'),
    Input('toggle-git-panel-btn', 'n_clicks'),
)
def toggle_git_panel(clicks):
    hidden = bool((clicks or 0) % 2)
    return ('workspace git-hidden' if hidden else 'workspace',
            'Show Git panel' if hidden else 'Hide Git panel',
            'Show Git panel' if hidden else 'Hide Git panel',
            'false' if hidden else 'true',
            'true' if hidden else 'false')

@app.callback(
    Output('new-deck-autocomplete-list', 'children'),
    Input('new-deck-commander-input', 'value')
)
def update_new_deck_autocomplete(search_term):
    if not search_term or len(search_term) < 3: return []
    suggestions = deck_manager.get_card_autocomplete(search_term)
    return [html.Option(value=name) for name in suggestions]

@app.callback(
    Output('set-cmdr-autocomplete-list', 'children'),
    Input('set-cmdr-input', 'value')
)
def update_set_cmdr_autocomplete(search_term):
    if not search_term or len(search_term) < 3: return []
    suggestions = deck_manager.get_card_autocomplete(search_term)
    return [html.Option(value=name) for name in suggestions]

@app.callback(
    Output('add-card-autocomplete-list', 'children'),
    Input('add-card-input', 'value')
)
def update_add_card_autocomplete(search_term):
    if not search_term or len(search_term) < 3: return []
    suggestions = deck_manager.get_card_autocomplete(search_term)
    return [html.Option(value=name) for name in suggestions]

@app.callback(
    Output('page-url', 'pathname'),
    Output('new-deck-result', 'data'),
    Input('create-deck-submit-btn', 'n_clicks'),
    State('new-deck-name-input', 'value'),
    State('new-deck-commander-input', 'value'),
    prevent_initial_call=True,
)
def create_deck_callback(n_clicks, deck_name, commander_name):
    if not n_clicks:
        return no_update, no_update
    if not deck_name:
        return no_update, make_notice('Deck Name is required.', False)
    if not commander_name:
        return no_update, make_notice('Please provide a commander.', False)
    folder_id = deck_manager.new_deck_id()
    success, message = deck_manager.create_new_deck(deck_name, commander_name, deck_id=folder_id)
    deck_id = deck_manager.get_deck_id(folder_id) if success else None
    path = '/decks/' + deck_id if deck_id else no_update
    return path, make_notice(message, success)

@app.callback(
    Output("new-deck-modal", "is_open"),
    [Input("open-new-deck-modal-btn", "n_clicks"),
     Input("close-new-deck-modal-btn", "n_clicks"),
     Input("new-deck-result", "data")],
    [State("new-deck-modal", "is_open")],
)
def toggle_new_deck_modal(open_clicks, close_clicks, result, is_open):
    ctx_id = ctx.triggered_id
    if ctx_id in ["open-new-deck-modal-btn", "close-new-deck-modal-btn"]:
        return not is_open
    if ctx_id == "new-deck-result" and result and result.get("success"):
        return False
    return is_open

@app.callback(
    Output("set-cmdr-modal", "is_open"),
    [Input("open-set-cmdr-modal-btn", "n_clicks"),
     Input("close-set-cmdr-modal-btn", "n_clicks"),
     Input("submit-cmdr-btn", "n_clicks"),
     Input("selected-deck", "data")],
    [State("set-cmdr-modal", "is_open")],
)
def toggle_set_cmdr_modal(open_clicks, close_clicks, submit_clicks, selected_deck, is_open):
    ctx_id = ctx.triggered_id
    if ctx_id == "selected-deck":
        return False
    if ctx_id in ["open-set-cmdr-modal-btn", "close-set-cmdr-modal-btn"]:
        return not is_open
    if ctx_id == "submit-cmdr-btn" and submit_clicks:
        return False
    return is_open


@app.callback(
    Output('git-action-refresh', 'data'),
    Output('merge-result', 'data'),
    Output('restore-result', 'data'),
    Input('confirm-restore-btn', 'n_clicks'),
    Input('merge-confirm-btn', 'n_clicks'),
    Input('delete-branch-confirm', 'submit_n_clicks'),
    Input('revert-commit-btn', 'n_clicks'),
    Input('discard-changes-confirm', 'submit_n_clicks'),
    State('selected-deck', 'data'),
    State('delete-branch-selector', 'value'),
    State('revert-commit-selector', 'value'),
    State('merge-source-selector', 'value'),
    State('merge-target-selector', 'value'),
    State('merge-preview-data', 'data'),
    State('restore-preview-data', 'data'),
    State('branch-operation', 'value'),
    prevent_initial_call=True,
)
def run_git_action(restore_clicks, merge_clicks, delete_clicks, revert_clicks, discard_clicks, deck, branch, commit, source, target, preview, restore_preview, operation='merge'):
    if not deck:
        return make_notice('Select a deck first.', False), no_update, {'success': False, 'message': 'Select a deck first.'}
    deck_path = os.path.join(DECK_REPO_PATH, deck)
    if ctx.triggered_id == 'confirm-restore-btn':
        success, message = git_manager.restore_deck_to_commit(deck_path, commit, restore_preview)
    elif ctx.triggered_id == 'merge-confirm-btn':
        if not preview or preview.get('mode', 'merge') != operation:
            success, message = False, 'The operation changed. Review a fresh preview before confirming.'
        elif operation == 'replace':
            success, message = git_manager.replace_target_deck(deck_path, source, target, preview)
        else:
            success, message = git_manager.merge_branches(deck_path, source, target, preview)
    elif ctx.triggered_id == 'delete-branch-confirm':
        success, message = git_manager.delete_branch(deck_path, branch)
    elif ctx.triggered_id == 'revert-commit-btn':
        success, message = git_manager.revert_commit(deck_path, commit)
    else:
        success, message = git_manager.discard_changes(deck_path)
    token = uuid.uuid4().hex
    result = {'success': success, 'message': message, 'token': token} if ctx.triggered_id == 'merge-confirm-btn' else no_update
    restore_result = {'success': success, 'message': message, 'token': token} if ctx.triggered_id == 'confirm-restore-btn' else no_update
    return make_notice(message, success), result, restore_result


@app.callback(
    Output('git-graph', 'children'),
    Output('delete-branch-selector', 'options'),
    Output('delete-branch-selector', 'value'),
    Output('revert-commit-selector', 'options'),
    Output('revert-commit-selector', 'value'),
    Output('history-result', 'data'),
    Input('history-modal', 'is_open'),
    Input('deck-display', 'children'),
    Input('git-action-refresh', 'data'),
    State('selected-deck', 'data'),
)
def refresh_git_panel(workspace_class, deck_display, refresh, deck):
    if not deck:
        return 'Select a deck.', [], None, [], None, no_update
    path = os.path.join(DECK_REPO_PATH, deck)
    try:
        commits = git_manager.get_restore_commits(path)
        active = git_manager.get_active_branch(path)
        branches = [{'label': b, 'value': b} for b in git_manager.get_branches(path) if b not in (active, 'main')]
        diagram = build_commit_graph(git_manager.get_commit_graph(path))
        return diagram, branches, None, commits, None, no_update
    except Exception as exc:
        return 'Unable to load history.', [], None, [], None, make_notice(f'Unable to load history: {exc}', False)

@app.callback(
    Output('deck-display', 'className'),
    Output('toggle-deleted-btn', 'children'),
    Output('toggle-deleted-btn', 'aria-pressed'),
    Input('toggle-deleted-btn', 'n_clicks'),
)
def toggle_deleted_cards(clicks):
    hidden = bool((clicks or 0) % 2)
    return ('deck-columns-container hide-deleted' if hidden else 'deck-columns-container',
            'Show deleted cards' if hidden else 'Hide deleted cards',
            'true' if hidden else 'false')

@app.callback(
    Output('merge-source-selector', 'options'),
    Output('merge-source-selector', 'value'),
    Output('merge-target-selector', 'options'),
    Output('merge-target-selector', 'value'),
    Input('selected-deck', 'data'),
    Input('branch-result', 'data'),
    Input('git-action-refresh', 'data'),
    Input('merge-source-selector', 'value'),
    State('merge-target-selector', 'value'),
)
def update_merge_branches(deck, branch_result, refresh, source, target):
    if not deck:
        return [], None, [], None
    path = os.path.join(DECK_REPO_PATH, deck)
    branches = git_manager.get_branches(path)
    active = git_manager.get_active_branch(path)
    current = active if active in branches else None
    reset = (ctx.triggered_id in (None, 'selected-deck')
             or (ctx.triggered_id == 'branch-result' and (branch_result or {}).get('notify'))
             or (ctx.triggered_id == 'git-action-refresh' and (refresh or {}).get('success')
                 and (refresh or {}).get('message', '').startswith(('Merged', 'Replaced deck'))))
    selected_source = current if reset or source not in branches else source
    selected_target = None if reset or target not in branches or target == selected_source else target
    source_options = [{'label': name, 'value': name} for name in branches]
    target_options = [{'label': name, 'value': name} for name in branches if name != selected_source]
    return (source_options, no_update if source == selected_source else selected_source,
            target_options, no_update if target == selected_target else selected_target)



@app.callback(
    Output('merge-modal', 'is_open'),
    Output('merge-preview-data', 'data'),
    Output('merge-preview', 'children'),
    Output('merge-confirm-btn', 'disabled'),
    Output('merge-confirm-btn', 'children'),
    Output('branch-operation', 'value'),
    Input('open-merge-modal-btn', 'n_clicks'),
    Input('cancel-merge-btn', 'n_clicks'),
    Input('merge-source-selector', 'value'),
    Input('merge-target-selector', 'value'),
    Input('selected-deck', 'data'),
    Input('merge-result', 'data'),
    Input('branch-operation', 'value'),
    State('merge-modal', 'is_open'),
)
def manage_merge_dialog(open_clicks, cancel_clicks, source, target, deck, result, operation, is_open):
    triggered = ctx.triggered_id
    if triggered in (None, 'selected-deck', 'cancel-merge-btn',
                     'merge-source-selector', 'merge-target-selector') or not deck:
        return False, None, '', True, 'Confirm Merge', 'merge'
    if triggered == 'merge-result':
        if result and result.get('success'):
            return False, None, '', True, 'Confirm Merge', 'merge'
        return True, None, html.P((result or {}).get('message', 'Action failed. Preview the changes again.'), className='merge-direction'), True, no_update, no_update
    if triggered == 'open-merge-modal-btn':
        operation = 'merge'
    elif triggered != 'branch-operation' or not is_open:
        return (no_update,) * 6
    path = os.path.join(DECK_REPO_PATH, deck)
    if operation == 'replace':
        preview = git_manager.preview_branch_replacement(path, source, target)
        enabled = preview.get('can_replace', False)
        label = 'Confirm Replacement'
    else:
        operation = 'merge'
        preview = git_manager.preview_merge(path, source, target)
        enabled = preview.get('can_merge', False)
        label = 'Confirm Merge'
    shop_url = deck_manager.build_mass_entry_url_for_changes(preview.get('changes', []))
    return True, preview, layout.build_merge_preview(preview, shop_url=shop_url), not enabled, label, operation

@app.callback(
    Output('deck-catalog', 'data'),
    Input('page-url', 'pathname'),
    Input('git-action-refresh', 'data'),
    Input('branch-result', 'data'),
    Input('deck-action-result', 'data'),
    Input('new-deck-result', 'data'),
)
def refresh_deck_catalog(pathname, action, branch, deck_action, new_deck):
    return deck_manager.get_deck_catalog()


@app.callback(
    Output('selected-deck', 'data'),
    Input('page-url', 'pathname'),
)
def select_deck_route(pathname):
    if not pathname:
        return None
    if pathname.startswith('/decks/'):
        return deck_manager.get_deck_slug_for_id(pathname[len('/decks/'):])
    if pathname.startswith('/deck/'):
        slug = unquote(pathname[len('/deck/'):])
        return slug if slug in deck_manager.get_available_decks() else None
    return None


@app.callback(
    Output('deck-library', 'hidden'),
    Output('deck-editor', 'hidden'),
    Output('editor-toolbar', 'hidden'),
    Output('deck-navigation', 'hidden'),
    Output('current-deck-name', 'children'),
    Output('deck-library-list', 'children'),
    Output('library-deck-count', 'children'),
    Output('library-overview', 'children'),
    Output('library-route-message', 'children'),
    Output('library-route-message', 'hidden'),
    Output('shop-decklist-link', 'href'),
    Output('shop-decklist-link', 'hidden'),
    Input('deck-catalog', 'data'),
    Input('library-filter', 'value'),
    Input('library-sort', 'value'),
    Input('page-url', 'pathname'),
)
def render_deck_page(catalog, query, sort_by, pathname):
    catalog = catalog or []
    selected = select_deck_route(pathname)
    current = next((deck for deck in catalog if deck['slug'] == selected), {'name': selected} if selected else None)
    editing = current is not None
    invalid = bool(pathname and pathname != '/' and not editing)
    count = len(catalog)
    query = (query or '').strip().casefold()
    filtered = [deck for deck in catalog if query in ' '.join([
        deck['name'], deck['commander'], deck.get('branch') or '',
    ]).casefold()]
    if sort_by == 'recent':
        filtered = sorted(filtered, key=lambda deck: (-(deck.get('updated_at') or 0), deck['name'].casefold()))
    elif sort_by == 'count':
        filtered = sorted(filtered, key=lambda deck: (-(deck.get('count') or 0), deck['name'].casefold()))
    else:
        filtered = sorted(filtered, key=lambda deck: deck['name'].casefold())
    dirty = sum(bool(deck.get('dirty')) for deck in catalog)
    overview = f"{dirty} {'deck has' if dirty == 1 else 'decks have'} uncommitted changes" if dirty else 'Your collection, with its history intact.'
    count_text = f"{len(filtered)} of {count} decks" if query else f"{count} {'deck' if count == 1 else 'decks'}"
    shop_url = deck_manager.build_mass_entry_url(selected) if editing and selected else None
    return (editing, not editing, not editing, not editing,
            current['name'] if editing else '', layout.build_deck_library(filtered, searching=bool(query)),
            count_text, overview,
            'Deck not found. Choose a deck below.' if invalid else '', not invalid,
            shop_url or '#', not bool(shop_url))



@app.callback(
    Output('revert-commit-btn', 'disabled'),
    Output('preview-restore-btn', 'disabled'),
    Input('revert-commit-selector', 'value'),
    Input('selected-deck', 'data'),
)
def enable_history_actions(commit_sha, deck):
    if not deck or not commit_sha:
        return True, True
    try:
        repo = git_manager.get_deck_repo(os.path.join(DECK_REPO_PATH, deck))
        if not repo or not repo.head.is_valid():
            return True, True
        commit = repo.commit(commit_sha)
        if not repo.is_ancestor(commit, repo.head.commit):
            return True, True
        return len(commit.parents) != 1, False
    except Exception:
        return True, True


@app.callback(
    Output('restore-preview-container', 'hidden'),
    Output('restore-preview-data', 'data'),
    Output('restore-preview', 'children'),
    Output('confirm-restore-btn', 'disabled'),
    Input('preview-restore-btn', 'n_clicks'),
    Input('cancel-restore-btn', 'n_clicks'),
    Input('revert-commit-selector', 'value'),
    Input('selected-deck', 'data'),
    Input('history-modal', 'is_open'),
    Input('restore-result', 'data'),
)
def manage_restore_preview(clicks, cancel, commit, deck, is_open, result):
    if not is_open or not deck or ctx.triggered_id != 'preview-restore-btn':
        return True, None, '', True
    preview = git_manager.preview_deck_restore(os.path.join(DECK_REPO_PATH, deck), commit)
    return False, preview, layout.build_restore_preview(preview), not preview.get('can_restore', False)


@app.callback(
    Output('history-modal', 'is_open'),
    Input('open-history-btn', 'n_clicks'),
    Input('close-history-btn', 'n_clicks'),
    Input('selected-deck', 'data'),
)
def toggle_history(open_clicks, close_clicks, deck):
    return ctx.triggered_id == 'open-history-btn' and bool(deck)


@app.callback(
    Output('git-status-message', 'children'),
    Output('git-status-message', 'className'),
    Output('status-container', 'hidden'),
    Input('branch-result', 'data'),
    Input('deck-action-result', 'data'),
    Input('git-action-refresh', 'data'),
    Input('new-deck-result', 'data'),
    Input('history-result', 'data'),
    Input('merge-preview-data', 'data'),
    Input('restore-preview-data', 'data'),
    Input('dismiss-status-btn', 'n_clicks'),
    Input('page-url', 'pathname'),
)
def render_status(branch, deck, git_action, new_deck, history, preview, restore_preview, dismiss, pathname=None):
    trigger = ctx.triggered_id
    if trigger in ('dismiss-status-btn', 'page-url') or 'page-url.pathname' in getattr(ctx, 'triggered_prop_ids', {}):
        return no_update, no_update, True
    if trigger in ('merge-preview-data', 'restore-preview-data'):
        data = preview if trigger == 'merge-preview-data' else restore_preview
        allowed = ('can_replace' if data and data.get('mode') == 'replace' else 'can_merge') if trigger == 'merge-preview-data' else 'can_restore'
        if not data:
            return no_update, no_update, no_update
        if data.get('ok') and data.get(allowed):
            if trigger == 'restore-preview-data':
                return no_update, no_update, no_update
            kind = 'Replacement' if data.get('mode') == 'replace' else 'Merge'
            event = make_notice(f"{kind} preview: +{data['added']} added, -{data['removed']} removed.", True)
        else:
            event = make_notice(data['message'], False)
    else:
        event = {'branch-result': branch, 'deck-action-result': deck,
                 'git-action-refresh': git_action, 'new-deck-result': new_deck,
                 'history-result': history}.get(trigger)
    if not event or not event.get('notify', True):
        return no_update, no_update, no_update
    message = event['message']
    warning = event.get('success') is False or any(word in message.lower() for word in (
        'warning', 'error', 'failed', 'conflict', 'not a git', 'cannot', 'no changes to commit'))
    return message, 'status-banner status-warning' if warning else 'status-banner status-success', False


if __name__ == '__main__':
    app.run(host='127.0.0.1', debug=DEBUG_MODE, port=PORT)
