from dash import dcc, html
import dash_bootstrap_components as dbc
import json
from datetime import datetime
from zoneinfo import ZoneInfo

def build_app_layout(catalog, available_branches=()):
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
        dcc.Location(id='page-url', refresh=False),
        dcc.Store(id='selected-deck'),
        dcc.Store(id='deck-catalog', data=catalog or []),
        # Header Toolbar
        html.Header([
            dcc.Link('Git Deck Manager', href='/', className='header-title brand-link'),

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
                        dbc.DropdownMenuItem('View plaintext', id='open-plaintext-btn', n_clicks=0),
                        dbc.DropdownMenuItem(divider=True),
                        dbc.DropdownMenuItem("Remove all cards", id="menu-remove-all", n_clicks=0, className="text-danger fw-bold"),
                    ],
                    color="secondary",
                    toggleClassName="header-btn manage-deck-toggle"
                )
            ], id='editor-toolbar', className='toolbar-controls', hidden=True),
            html.Button('+ New Deck', id='open-new-deck-modal-btn', n_clicks=0,
                        className='action-btn btn-secondary header-btn'),
        ], className='top-bar'),
        html.Nav([
            dcc.Link('All Decks', href='/', className='back-to-decks'),
            html.Span('/', className='breadcrumb-divider', **{'aria-hidden': 'true'}),
            html.H1(id='current-deck-name'),
            html.Span('/', className='breadcrumb-divider', **{'aria-hidden': 'true'}),
            html.Span(id='current-deck-branch', className='deck-branch', hidden=True,
                      **{'aria-label': 'Current branch'}),
            html.Div([
                html.A('Shop decklist', id='shop-decklist-link', href='#', target='_blank',
                       rel='noopener noreferrer', className='shop-decklist-link', hidden=True),
                html.A('Shop uncommitted additions', id='shop-uncommitted-link',
                       target='_blank', rel='noopener noreferrer', role='link', tabIndex=-1,
                       className='shop-uncommitted-link', **{'aria-disabled': 'true'}),
            ], className='deck-shopping-actions'),
        ], id='deck-navigation', className='deck-navigation', hidden=True,
            **{'aria-label': 'Deck navigation'}),

        dbc.Modal([
            dbc.ModalHeader(dbc.ModalTitle('Plaintext deck')),
            dbc.ModalBody([
                html.P('Current branch decklist, including uncommitted changes.', className='git-help'),
                html.P(id='plaintext-error', className='git-help', role='status'),
                html.Label('Plaintext decklist', htmlFor='plaintext-deck', className='visually-hidden'),
                dcc.Textarea(id='plaintext-deck', value='', readOnly=True,
                             className='plaintext-deck'),
            ]),
            dbc.ModalFooter([
                html.Span('Copy decklist'),
                dcc.Clipboard(id='copy-plaintext', content='', title='Copy decklist'),
                dbc.Button('Close', id='close-plaintext-btn', color='secondary', n_clicks=0),
            ]),
        ], id='plaintext-modal', is_open=False, size='lg'),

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
        ], id='status-container', className='status-container', hidden=True),

        html.Main([
            html.Div([
                html.Div([
                    html.H1('Your decks'),
                    html.P('Pick up a build, explore a branch, or start something new.'),
                    html.Div(id='library-overview', className='library-overview'),
                ]),
                html.Span(id='library-deck-count', className='library-count'),
            ], className='library-heading'),
            html.Div([
                html.Div([
                    html.Label('Find a deck', htmlFor='library-filter', className='visually-hidden'),
                    dcc.Input(id='library-filter', type='search', placeholder='Find a deck, commander, or branch...',
                              className='library-search', debounce=False),
                ], className='library-search-group'),
                html.Div([
                    html.Label('Sort', htmlFor='library-sort', className='control-label'),
                    dcc.Dropdown(id='library-sort', value='recent', clearable=False,
                                 options=[{'label':'Recently edited','value':'recent'},
                                          {'label':'Name','value':'name'},
                                          {'label':'Card count','value':'count'}]),
                ], className='library-sort-group'),
            ], className='library-tools'),
            html.P(id='library-route-message', className='library-route-message', hidden=True),
            html.Div(id='deck-library-list', children=build_deck_library(sorted(
                catalog or [],
                key=lambda deck: (-(deck.get('updated_at') or 0), deck['name'].casefold()),
            ))),
        ], id='deck-library', className='deck-library', hidden=True),

        html.Div([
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
        ], id='deck-editor', hidden=True),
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


def build_merge_preview(preview, comparison_text='Card quantities compared with the target branch, including the sideboard.', shop_url=None):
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
        html.A('Shop additions', href=shop_url, target='_blank', rel='noopener noreferrer',
               className='btn merge-shop-link') if shop_url else None,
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


def build_deck_library(decks, searching=False):
    if not decks:
        return html.Div([
            html.H2('No matching decks' if searching else 'No decks yet'),
            html.P('Try a different deck, commander, or branch name.' if searching else
                   'Use New Deck to create your first deck and choose a commander.'),
        ], className='library-empty')
    rows = []
    for deck in decks:
        art = html.Img(src=deck['image'], alt='') if deck.get('image') else html.Span(
            deck['name'][:1].upper(), className='library-cover-initial', **{'aria-hidden':'true'})
        latest = deck.get('latest_commit') or 'No commits yet'
        date_text = ''
        if deck.get('committed_at'):
            try:
                date_text = datetime.fromisoformat(deck['committed_at']).astimezone(ZoneInfo('America/Los_Angeles')).strftime('%b %d, %Y')
            except ValueError:
                pass
        dirty = deck.get('dirty', False)
        status = 'Uncommitted edits' if dirty else 'Unable to read' if deck.get('error') else 'Committed' if deck.get('latest_commit') else 'No commits yet'
        changes = [html.Span(f"+{deck.get('added', 0)}", className='library-added'),
                   html.Span(f"-{deck.get('removed', 0)}", className='library-removed')] if dirty and (deck.get('added') or deck.get('removed')) else []
        branch_count = deck.get('branch_count', 0)
        rows.append(html.Li(dcc.Link([
            html.Div([
                art,
                html.Code(deck.get('branch') or 'Not versioned', className='library-branch',
                          title=deck.get('branch') or 'Not versioned'),
            ], className='library-cover' + ('' if deck.get('image') else ' library-cover-empty')),
            html.Div([
                html.Div([
                    html.Span(status, className='library-status' + (' library-dirty' if dirty else '')),
                    html.Div(changes, className='library-change-counts'),
                ], className='library-card-status'),
                html.H2(deck['name']),
                html.P(deck['commander'], className='library-commander'),
                html.Div([
                    html.Div([html.Strong(str(deck['count']) if deck['count'] is not None else '—'), html.Span('cards')]),
                    html.Div([html.Strong(str(branch_count)), html.Span('branch' if branch_count == 1 else 'branches')]),
                    html.Span(className='library-open-arrow', **{'aria-hidden':'true'}),
                ], className='library-card-facts'),
                html.Div([
                    html.Span(latest, title=latest),
                    html.Time(date_text, dateTime=deck.get('committed_at') or '') if date_text else None,
                ], className='library-latest', title='Latest commit'),
            ], className='library-card-body'),
        ], href='/decks/' + deck['id'], className='library-deck-link')))
    return html.Ul(rows, className='library-decks', **{'aria-label':'All decks'})
