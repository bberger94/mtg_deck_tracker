from dash import dcc, html
import dash_bootstrap_components as dbc
import os
import json
from config import DECK_REPO_PATH

def get_deck_options(available_decks):
    deck_options = []
    for d in available_decks:
        label = d
        meta_path = os.path.join(DECK_REPO_PATH, d, "meta.json")
        if os.path.exists(meta_path):
            try:
                with open(meta_path, 'r', encoding='utf-8') as f:
                    label = json.load(f).get("name", d)
            except Exception:
                pass
        deck_options.append({'label': label, 'value': d})

    return deck_options


def build_app_layout(available_decks, available_branches):
    deck_options = get_deck_options(available_decks)

    git_panel = html.Aside([
        html.Div([
            html.H2('Version Control', className='git-panel-title'),
            dbc.Button('History', id='open-history-btn', n_clicks=0,
                       color='secondary', className='git-history-btn'),
        ], className='git-panel-header'),
        dcc.Store(id='git-action-refresh'),
        dcc.Store(id='branch-result'),
        dcc.Store(id='deck-action-result'),
        dcc.Store(id='new-deck-result'),
        dcc.Store(id='history-result'),

        html.Section([
            html.Label('Select Branch', htmlFor='branch-selector', className='git-section-label'),
            dcc.Dropdown(
                id='branch-selector',
                options=[{'label': b, 'value': b} for b in available_branches] + [{'label': '+ Create New Branch', 'value': '_create_new_'}],
                value=available_branches[0] if available_branches else None,
                clearable=False,
            ),
            html.Div([
                dbc.Input(id='new-branch-input', type='text', placeholder='New branch name...', autoComplete='off'),
                dbc.Button('Create', id='create-branch-btn', n_clicks=0, color='secondary'),
            ], id='create-branch-container', className='d-none'),
        ], className='git-section git-branch-section', **{'aria-label': 'Branch selection'}),

        html.Section([
            html.Label('Commit Changes', htmlFor='commit-msg-input', className='git-section-label'),
            html.Div([
                dbc.Input(id='commit-msg-input', type='text', placeholder='Commit message...', autoComplete='off'),
                dbc.Button('Commit', id='commit-btn', n_clicks=0, color='primary'),
            ], className='git-commit-row'),
            dcc.ConfirmDialogProvider(
                children=dbc.Button('Discard Uncommitted Changes', color='danger',
                                    className='git-discard-btn',
                                    title='Restore tracked files to the latest commit. Untracked files are kept.'),
                id='discard-changes-confirm',
                message='Permanently discard all staged and unstaged changes to tracked files?',
            ),
        ], className='git-section', **{'aria-label': 'Commit changes'}),

        html.Div([
            html.H3('Branch changes', className='git-section-title'),
            html.Div([
                html.Label('Source', htmlFor='merge-source-selector', className='control-label'),
                dcc.Dropdown(id='merge-source-selector', clearable=False, placeholder='Choose Source Branch...'),
            ], className='merge-sidebar-row'),
            html.Div([
                html.Label('Target', htmlFor='merge-target-selector', className='control-label'),
                dcc.Dropdown(id='merge-target-selector', clearable=True, placeholder='Choose Target Branch...'),
            ], className='merge-sidebar-row'),
            dbc.Button('Preview changes', id='open-merge-modal-btn', n_clicks=0,
                       color='secondary', className='merge-preview-btn'),
        ], className='git-section merge-sidebar'),

        html.Details([
            html.Summary("Additional Actions"),
            html.Div([
                html.Label("Delete Branch", htmlFor="delete-branch-selector", className="fw-bold"),
                dcc.Dropdown(id='delete-branch-selector', placeholder='Select a branch'),
                html.P("Deletes the branch even if it has unmerged commits. Switch away from the current branch first.", className='git-help'),
                dcc.ConfirmDialogProvider(
                    children=dbc.Button('Delete Branch', color='danger', className='my-2'),
                    id='delete-branch-confirm',
                    message='Delete the selected branch, including any unmerged work?'
                ),
            ], className='git-advanced-body'),
        ], className='git-advanced'),
    ], id='git-panel', className='git-panel', **{'aria-label': 'Git management'})

    return html.Div([
        # Header Toolbar
        html.Header([
            html.H1("Git Deck Manager", className="header-title"),

            html.Div([
                # Card search
                html.Div([
                    html.Label("Add a card", htmlFor="add-card-input", className="visually-hidden"),
                    dcc.Input(
                        id='add-card-input',
                        type='text',
                        placeholder='Search and add card...',
                        autoComplete='off',
                        list='add-card-autocomplete-list',
                        className='form-control header-btn add-card-search'
                    ),
                    html.Datalist(id='add-card-autocomplete-list'),
                    dbc.Button('Add', id='add-card-btn', n_clicks=0, color="primary", className="header-btn ms-2")
                ], className="card-search-group"),
                # --------------------------------


                html.Button('+ New Deck', id='open-new-deck-modal-btn', n_clicks=0, className='action-btn btn-secondary header-btn'),

                html.Div([
                    html.Label("Deck", htmlFor="deck-selector", className="control-label"),
                    dcc.Dropdown(
                        id='deck-selector',
                        options=deck_options,
                        value=available_decks[0] if available_decks else None,
                        clearable=False,
                        className="custom-dropdown deck-select"
                    )
                ], className="control-unit deck-control"),

                html.Div([
                    html.Label("Sort By", htmlFor="sort-selector", className="control-label"),
                    dcc.Dropdown(
                        id='sort-selector',
                        options=[{'label': 'Name', 'value': 'name'}, {'label': 'Mana', 'value': 'cmc'}],
                        value='name',
                        clearable=False,
                        className="custom-dropdown branch-select"
                    )
                ], className="control-unit sort-control"),

                # Manage Deck Dropdown
                dbc.DropdownMenu(
                    label="Manage Deck",
                    children=[
                        dbc.DropdownMenuItem("Bulk Add Cards", id="open-bulk-add-modal-btn", n_clicks=0),
                        dbc.DropdownMenuItem("Set Commander", id="open-set-cmdr-modal-btn", n_clicks=0),
                        dbc.DropdownMenuItem(divider=True),
                        dbc.DropdownMenuItem("Remove all cards", id="menu-remove-all", n_clicks=0, className="text-danger fw-bold"),
                    ],
                    color="secondary",
                    toggleClassName="header-btn manage-deck-toggle"
                )
            ], className="toolbar-controls"),
        ], className='top-bar'),

        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle('History'), close_button=False),
            dbc.ModalBody([
                html.Div(id='git-graph', className='git-graph', role='region', tabIndex=0,
                         **{'aria-label': 'Commit history, newest first'}),
                html.Div([
                    html.Label('Selected commit', htmlFor='revert-commit-selector', className='fw-bold mb-2'),
                    dcc.Dropdown(id='revert-commit-selector', placeholder='Choose a commit on the current branch...', clearable=True),
                    html.Div([
                        dbc.Button('Revert this commit', id='revert-commit-btn', n_clicks=0,
                                   color='secondary', disabled=True),
                        dbc.Button('Restore deck to this commit', id='preview-restore-btn', n_clicks=0,
                                   color='primary', disabled=True),
                    ], className='history-actions'),
                    html.P('Revert undoes one regular commit. Restore brings the deck back to the selected snapshot, including root and merge commits.', className='git-help'),
                ], className='history-selection'),
                dcc.Store(id='restore-preview-data'),
                dcc.Store(id='restore-result'),
                html.Div([
                    html.H3('Restore preview', className='git-section-title'),
                    dcc.Loading(html.Div(id='restore-preview', role='status'), type='dot', delay_show=200),
                    html.Div([
                        dbc.Button('Cancel restore', id='cancel-restore-btn', n_clicks=0, color='secondary'),
                        dbc.Button('Confirm Restore', id='confirm-restore-btn', n_clicks=0,
                                   color='primary', disabled=True),
                    ], className='history-actions'),
                ], id='restore-preview-container', hidden=True),
            ]),
            dbc.ModalFooter(dbc.Button('Close', id='close-history-btn', n_clicks=0, color='secondary')),
        ], id='history-modal', is_open=False, centered=True, size='lg'),

        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle('Branch changes'), close_button=False),
            dbc.ModalBody([
                dcc.Store(id='merge-preview-data'),
                dcc.Store(id='merge-result'),
                html.Label('Operation', className='fw-bold mb-2', id='branch-operation-label'),
                dcc.RadioItems(
                    id='branch-operation', value='merge',
                    options=[{'label': 'Merge changes', 'value': 'merge'},
                             {'label': 'Replace target deck', 'value': 'replace'}],
                    className='branch-operation',
                ),
                dcc.Loading(html.Div(id='merge-preview', role='status', className='merge-preview'),
                            type='dot', delay_show=200),
            ]),
            dbc.ModalFooter([
                dbc.Button('Cancel', id='cancel-merge-btn', n_clicks=0, color='secondary'),
                dbc.Button('Confirm Merge', id='merge-confirm-btn', n_clicks=0, color='primary', disabled=True),
            ]),
        ], id='merge-modal', is_open=False, centered=True, size='lg'),

        # --- Set Commander Modal (Small) ---
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Set Commander")),
            dbc.ModalBody([
                html.Label("Search for a Commander", className="fw-bold mb-1"),
                dcc.Input(
                    id='set-cmdr-input',
                    type='text',
                    placeholder='Enter card name...',
                    autoComplete='off',
                    list='set-cmdr-autocomplete-list',
                    className='form-control mb-4'
                ),
                html.Datalist(id='set-cmdr-autocomplete-list')
            ]),
            dbc.ModalFooter([
                dbc.Button("Cancel", id="close-set-cmdr-modal-btn", className="me-auto", n_clicks=0, color="light"),
                dbc.Button("Set", id="submit-cmdr-btn", color="primary", n_clicks=0)
            ])
        ], id="set-cmdr-modal", is_open=False, centered=True, size="sm"),

        # --- Bulk Add Modal ---
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Bulk Add Cards")),
            dbc.ModalBody([
                html.P("Paste card names below (e.g., '1 Sol Ring' or just 'Sol Ring' on each line).", className="text-muted small mb-2"),
                dbc.Textarea(id="bulk-add-textarea", placeholder="1 Sol Ring\n1 Arcane Signet\n...", className="mb-3 bulk-textarea", title="Ctrl+Enter or Command+Enter to add cards"),
            ]),
            dbc.ModalFooter([
                dbc.Button("Cancel", id="close-bulk-add-modal-btn", className="me-auto", n_clicks=0, color="light"),
                dbc.Button("Add Cards", id="bulk-add-submit-btn", color="primary", n_clicks=0)
            ])
        ], id="bulk-add-modal", is_open=False, centered=True, size="lg"),

        # --- New Deck Modal ---
        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle("Create Deck")),
            dbc.ModalBody([
                html.Label("Deck Name (Required)", className="fw-bold mb-1"),
                dbc.Input(id='new-deck-name-input', type='text', placeholder='e.g., My Slivers Deck', autoComplete='off', className="mb-4"),

                html.Label("Specify a Commander", className="fw-bold mb-1"),
                dcc.Input(
                    id='new-deck-commander-input',
                    type='text',
                    placeholder='Search commander...',
                    autoComplete='off',
                    list='new-deck-autocomplete-list',
                    className='form-control mb-4'
                ),
                html.Datalist(id='new-deck-autocomplete-list')
            ]),
            dbc.ModalFooter([
                dbc.Button("Cancel", id="close-new-deck-modal-btn", className="me-auto", n_clicks=0, color="light"),
                dbc.Button("Create Deck", id="create-deck-submit-btn", color="primary", n_clicks=0)
            ])
        ], id="new-deck-modal", is_open=False, centered=True),

        html.Div([
            html.Div(id='git-status-message', className='status-banner status-success', children='Ready', role='status'),
            html.Button(html.Span(className='remove-mark', **{'aria-hidden': 'true'}),
                        id='dismiss-status-btn', n_clicks=0, className='status-dismiss',
                        title='Dismiss message', **{'aria-label': 'Dismiss message'}),
        ], id='status-container', className='status-container'),

        html.Div([
            git_panel,
            html.Div([
                html.Button(
                    html.Span(className='sidebar-chevron', **{'aria-hidden': 'true'}),
                    id='toggle-git-panel-btn', n_clicks=0, className='sidebar-toggle',
                    title='Hide Git panel',
                    **{'aria-label': 'Hide Git panel', 'aria-expanded': 'true', 'aria-controls': 'git-panel'}
                ),
            ], className='git-edge'),
            html.Div([
                html.Div([
                    html.H2('Card preview', className='preview-heading'),
                    html.Div([
                        html.P('Hover or focus a card to preview it.', className='preview-empty'),
                        html.Img(id='fixed-preview-img', alt="Hover a card to preview")
                    ], className='preview-card-container')
                ], className='sidebar-preview'),
                dcc.Loading(html.Div(id='deck-display', className='deck-columns-container'), type='dot', delay_show=300, parent_className='deck-loading')
            ], className='main-layout')
        ], id='workspace', className='workspace'),
        html.Footer([
            html.Span('Cards', className='deck-stat-label'),
            html.Strong('0', id='deck-card-count', className='deck-stat-value'),
            html.Span('+0', id='deck-added-count', className='deck-stat-delta stat-added',
                      title='Cards added since the latest commit'),
            html.Span('-0', id='deck-removed-count', className='deck-stat-delta stat-removed',
                      title='Cards removed since the latest commit'),
            html.Button('Hide deleted cards', id='toggle-deleted-btn', n_clicks=0,
                        className='deleted-toggle', **{'aria-pressed': 'false'}),
        ], className='deck-stats-bar', role='status',
            title='Mainboard card count, including the commander and all copies.'),
    ])

def build_deck_columns(grouped_cards, sort_by="name"):
    TYPE_ORDER = ["Commander", "Creatures", "Sorceries", "Instants", "Planeswalkers", "Enchantments", "Artifacts", "Lands", "Other"]
    columns = []
    for card_type in TYPE_ORDER:
        if card_type in grouped_cards:
            cards = grouped_cards[card_type]
            total_count = sum(c['qty'] for c in cards if c.get('change') != 'deleted')

            if sort_by == 'cmc':
                cards = sorted(cards, key=lambda c: (c['cmc'], c['name']))
            else:
                cards = sorted(cards, key=lambda c: c['name'])

            card_rows = []
            for c in cards:
                change = c.get('change', '')
                is_deleted = change == 'deleted'
                label = f"{c['qty']} deleted" if is_deleted else (f"+{c.get('added_qty', c['qty'])} added" if change == 'added' else '')
                children = [html.A([
                    html.Span(f"{c['qty']}", className='card-qty'),
                    html.Span(c['name'], className='card-name'),
                ], href=c.get('scryfall_uri', '#'), target='_blank', className='card-link')]
                if label:
                    children.append(html.Span(label, className='card-change-label'))
                if is_deleted:
                    children.append(html.Button(
                        html.Img(src='/assets/undo.svg', alt='', **{'aria-hidden': 'true'}),
                        id={'type': 'restore-card-btn', 'index': json.dumps([c['name'], card_type == 'Commander'])},
                        className='delete-btn restore-btn', n_clicks=0,
                        title=f"Restore one {c['name']}", **{'aria-label': f"Restore one {c['name']}"},
                    ))
                else:
                    children.append(html.Button(
                        html.Span(className='remove-mark', **{'aria-hidden': 'true'}),
                        id={'type': 'delete-card-btn', 'index': c['name']}, className='delete-btn',
                        title=f"Remove one {c['name']}", **{'aria-label': f"Remove one {c['name']}"}
                    ))
                card_rows.append(html.Div(children,
                    className='card-row' + (f' card-{change}' if change else ''),
                    **{'data-image': c['image_uri'] or ''}))

            columns.append(html.Div([
                html.Div([html.Span(card_type), html.Span(str(total_count), className='type-count')], className='type-header'),
                html.Div(card_rows)
            ], className='type-column'))

    return columns


def build_merge_preview(preview, comparison_text='Card quantities compared with the target branch, including the sideboard.'):
    if not preview.get('ok'):
        return html.P(preview['message'], className='merge-direction')
    rows = [html.Li([
        html.Span(f"{change['delta']:+d}", className='merge-change-qty'),
        html.Span(change['name']),
        html.Span('Sideboard', className='merge-section-label') if change['section'] == 'sideboard' else None,
    ], className='merge-change-added' if change['delta'] > 0 else 'merge-change-removed')
        for change in preview['changes']]
    return html.Div([
        html.P(preview['message'], className='merge-direction'),
        html.P('Only deck.txt and meta.json are replaced. The source is not recorded as merged. Earlier merges stay in history; merging those branches again will not reapply their removed changes.', className='git-help')
            if preview.get('mode') == 'replace' else None,
        html.P('meta.json will be removed because it does not exist on the source branch.', className='git-help')
            if preview.get('mode') == 'replace' and preview.get('metadata_removed') else None,
        html.Div([
            html.Span(f"(+{preview['added']}) added", className='merge-change-added'),
            html.Span(f"(-{preview['removed']}) removed", className='merge-change-removed'),
        ], className='merge-change-summary'),
        html.P(comparison_text, className='git-help'),
        html.P(f"Commander: {preview['commander_before'] or 'None'} → {preview['commander_after'] or 'None'}")
            if preview.get('commander_before') != preview.get('commander_after') else None,
        html.Ul(rows, className='merge-change-list') if rows else html.P('No card quantity changes.'),
        html.Details([
            html.Summary(f"Files changed ({len(preview['files'])})"),
            html.Ul([html.Li(name) for name in preview['files']]),
        ], className='merge-file-list'),
    ])


def build_restore_preview(preview):
    return html.Div([
        build_merge_preview(preview, 'Card changes from the current deck to the selected commit, including the sideboard.'),
        html.P('meta.json will be removed because it did not exist in this commit.', className='git-help')
            if preview.get('metadata_removed') else None,
    ])
