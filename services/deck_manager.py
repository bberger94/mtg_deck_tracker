import os
import json
import logging
import re
import requests
import base64
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from config import DECK_REPO_PATH, SCRYFALL_API_BASE, SCRYFALL_USER_AGENT
from . import parser
from . import scryfall_cache
from . import git_manager

def get_available_decks():
    decks = []
    if os.path.exists(DECK_REPO_PATH):
        for item in os.listdir(DECK_REPO_PATH):
            item_path = os.path.join(DECK_REPO_PATH, item)
            if os.path.isdir(item_path) and os.path.exists(os.path.join(item_path, "deck.txt")):
                decks.append(item)
    return sorted(decks)

def _encode_deck_id(deck_uuid):
    return base64.urlsafe_b64encode(deck_uuid.bytes).decode('ascii').rstrip('=')

def new_deck_id():
    return _encode_deck_id(uuid.uuid4())

def is_deck_id(value):
    parsed = _parse_deck_id(value)
    return parsed is not None and value == _encode_deck_id(parsed)

def _parse_deck_id(deck_id):
    try:
        return uuid.UUID(deck_id)
    except (TypeError, ValueError, AttributeError):
        if not isinstance(deck_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{22}', deck_id):
            return None
        raw_id = base64.urlsafe_b64decode(deck_id + '==')
        if len(raw_id) != 16:
            return None
        deck_uuid = uuid.UUID(bytes=raw_id)
        return deck_uuid if _encode_deck_id(deck_uuid) == deck_id else None

def get_deck_id(deck_slug):
    """Use the repository directory ID, or the sidecar for a legacy directory."""
    path = os.path.join(DECK_REPO_PATH, deck_slug)
    if not os.path.isdir(path):
        return None
    if is_deck_id(deck_slug):
        return deck_slug

    id_path = os.path.join(path, '.deck-id')
    try:
        with open(id_path, encoding='ascii') as file:
            deck_uuid = _parse_deck_id(file.read().strip())
            if deck_uuid is None:
                raise ValueError('Invalid deck ID')
    except (OSError, ValueError):
        deck_uuid = uuid.uuid4()
        with open(id_path, 'w', encoding='ascii') as file:
            file.write(_encode_deck_id(deck_uuid) + '\n')

    repo = git_manager.get_deck_repo(path)
    if repo:
        exclude_path = os.path.join(repo.git_dir, 'info', 'exclude')
        os.makedirs(os.path.dirname(exclude_path), exist_ok=True)
        with open(exclude_path, 'a+', encoding='utf-8') as file:
            file.seek(0)
            excludes = {line.strip() for line in file}
            if '.deck-id' not in excludes:
                file.seek(0, os.SEEK_END)
                if excludes:
                    file.write('\n')
                file.write('.deck-id\n')
    return _encode_deck_id(deck_uuid)

def get_deck_slug_for_id(deck_id):
    target_uuid = _parse_deck_id(deck_id)
    if target_uuid is None:
        return None
    folder_id = _encode_deck_id(target_uuid)
    if (Path(DECK_REPO_PATH) / folder_id / 'deck.txt').is_file():
        return folder_id
    for slug in get_available_decks():
        if _parse_deck_id(get_deck_id(slug)) == target_uuid:
            return slug
    return None

def _mass_entry_card_name(name):
    return re.split(r'\s+//?\s+', name, maxsplit=1)[0]

def _mass_entry_line(card, quantity):
    entry = f"{quantity} {_mass_entry_card_name(card['name'])}"
    if card.get('set') and card.get('number'):
        product = scryfall_cache.get_tcgplayer_product(card['name'], card['set'], card['number'])
        if product['exact'] and product['product_id']:
            return f"{quantity}-{product['product_id']}"
        entry += f" [{card['set'].upper()}] {card['number']}"
    return entry

def build_mass_entry_url_for_changes(changes):
    entries = [
        _mass_entry_line(change, change['delta'])
        for change in changes or []
        if change.get('delta', 0) > 0
    ]
    if not entries:
        return None
    query = urlencode({'productline': 'Magic', 'c': '||'.join(entries)})
    return f'https://www.tcgplayer.com/massentry?{query}'

def build_mass_entry_url(deck_slug):
    deck_path = os.path.join(DECK_REPO_PATH, deck_slug, 'deck.txt')
    deck = parser.parse_deck(deck_path)
    entries = [
        _mass_entry_line(card, card['qty'])
        for section in ('mainboard', 'sideboard')
        for card in deck[section]
    ]
    if not entries:
        return None
    query = urlencode({'productline': 'Magic', 'c': '||'.join(entries)})
    return f'https://www.tcgplayer.com/massentry?{query}'

def build_uncommitted_mass_entry_url(deck_slug):
    """Shop positive printing deltas in the working deck relative to HEAD."""
    deck_path = os.path.join(DECK_REPO_PATH, deck_slug, 'deck.txt')
    current = parser.parse_deck(deck_path)
    committed = git_manager.get_committed_deck(deck_path)
    baseline = parser.parse_deck_text(committed or '')
    # Moving a card between mainboard and sideboard requires no extra copy.
    before = {'mainboard': baseline['mainboard'] + baseline['sideboard'], 'sideboard': []}
    after = {'mainboard': current['mainboard'] + current['sideboard'], 'sideboard': []}
    return build_mass_entry_url_for_changes(git_manager._printing_changes(before, after))

def get_deck_catalog(slugs=None):
    """Summarize decks locally; opening the library must not fetch every card."""
    from collections import Counter
    cache = scryfall_cache.load_cache()
    decks = []
    for slug in get_available_decks() if slugs is None else slugs:
        path = os.path.join(DECK_REPO_PATH, slug)
        deck_id = get_deck_id(slug)
        name = slug
        try:
            with open(os.path.join(path, 'meta.json'), encoding='utf-8') as file:
                name = json.load(file).get('name') or slug
        except (OSError, ValueError, AttributeError):
            pass
        repo = None
        try:
            cards = parser.parse_deck(os.path.join(path, 'deck.txt'))['mainboard']
            commander = cards[0] if cards else None
            image = ''
            if commander:
                key = f"{commander['set'].lower()}_{commander['number'].lower()}"
                image = cache.get(key, {}).get('art_uri') or cache.get(key, {}).get('image_uri') or ''
            repo = git_manager.get_deck_repo(path)
            dirty = repo.is_dirty(untracked_files=True) if repo else False
            added = removed = 0
            if repo and dirty:
                old = parser.parse_deck_text(git_manager.get_committed_deck(os.path.join(path, 'deck.txt')) or '')['mainboard']
                before = Counter()
                after = Counter()
                for card in old:
                    before[card['name'].casefold()] += card['qty']
                for card in cards:
                    after[card['name'].casefold()] += card['qty']
                added = sum((after - before).values())
                removed = sum((before - after).values())
            latest = repo.head.commit if repo and repo.head.is_valid() else None
            decks.append({
                'id': deck_id, 'slug': slug, 'name': str(name),
                'commander': commander['name'] if commander else 'Commander not set',
                'count': sum(card['qty'] for card in cards), 'image': image,
                'branch': git_manager.get_active_branch(path) if repo else None,
                'dirty': dirty, 'added': added, 'removed': removed,
                'branch_count': len(repo.branches) if repo else 0,
                'latest_commit': latest.summary if latest else None,
                'committed_at': latest.committed_datetime.isoformat() if latest else None,
                'updated_at': max(os.path.getmtime(os.path.join(path, 'deck.txt')),
                                  os.path.getmtime(os.path.join(path, 'meta.json')) if os.path.exists(os.path.join(path, 'meta.json')) else 0,
                                  latest.committed_date if latest else 0),
                'error': None,
            })
        except (OSError, ValueError, git_manager.git.GitError) as exc:
            decks.append({'id': deck_id, 'slug': slug, 'name': str(name), 'commander': 'Unable to read deck',
                          'count': None, 'image': '', 'branch': None, 'dirty': False,
                          'error': str(exc)})
        finally:
            if repo is not None:
                repo.close()
    return sorted(decks, key=lambda deck: (deck['name'].casefold(), deck['slug']))


def get_grouped_deck_data(deck_file_path):
    current = parser.parse_deck(deck_file_path)
    committed_text = git_manager.get_committed_deck(deck_file_path)
    baseline = parser.parse_deck_text(committed_text) if committed_text is not None else current

    def aggregate(deck):
        cards = {}
        for index, card in enumerate(deck.get('mainboard', [])):
            # Compare quantities by name and commander role, not line order or printing.
            key = (card['name'].casefold(), index == 0)
            if key in cards:
                cards[key]['qty'] += card['qty']
            else:
                cards[key] = dict(card)
        return cards

    current_cards, old_cards = aggregate(current), aggregate(baseline)
    grouped = {}

    def add_row(key, card, qty, status, delta=0):
        info = scryfall_cache.get_card_info(card['name'], card['set'], card['number'])
        category = 'Commander' if key[1] else scryfall_cache.get_primary_type(info.get('type_line', 'Unknown'))
        grouped.setdefault(category, []).append({
            'qty': qty, 'name': card['name'],
            'image_uri': info.get('image_uri'), 'cmc': info.get('cmc', 0),
            'scryfall_uri': info.get('scryfall_uri', ''),
            'change': status, 'added_qty': delta,
        })

    for key, card in current_cards.items():
        delta = card['qty'] - old_cards.get(key, {}).get('qty', 0)
        add_row(key, card, card['qty'], 'added' if delta > 0 else '', max(delta, 0))
    for key, card in old_cards.items():
        removed = card['qty'] - current_cards.get(key, {}).get('qty', 0)
        if removed > 0:
            add_row(key, card, removed, 'deleted')
    return grouped

def add_card_from_search(deck_file_path, query):
    """Use an explicit matching name, otherwise the first autocomplete result."""
    query = (query or '').strip()
    if not query:
        return False, 'Enter a card name to search.'
    suggestions = get_card_autocomplete(query)
    if not suggestions:
        return False, 'No matching cards found. Try a longer card name.'
    name = next((name for name in suggestions if name.casefold() == query.casefold()), suggestions[0])
    return bulk_add_cards(deck_file_path, f'1 {name}')


def restore_deleted_card(deck_file_path, card_name, is_commander=False):
    """Restore one missing copy from HEAD, keeping its printing and tags."""
    committed = git_manager.get_committed_deck(deck_file_path)
    if committed is None:
        return False, "No committed deck to restore from."
    baseline = parser.parse_deck_text(committed)['mainboard']
    originals = [card for i, card in enumerate(baseline)
                 if card['name'].casefold() == card_name.casefold() and (i == 0) == is_commander]
    if not originals:
        return False, "Card not found in the committed deck."
    deck = parser.parse_deck(deck_file_path)
    mainboard = deck['mainboard']
    matches = [card for i, card in enumerate(mainboard)
               if card['name'].casefold() == card_name.casefold() and (i == 0) == is_commander]
    if sum(c['qty'] for c in matches) >= sum(c['qty'] for c in originals):
        return False, "No deleted copies remain to restore."
    if not mainboard and not is_commander:
        return False, "Restore the commander first, then restore other cards."
    if matches:
        matches[0]['qty'] += 1
    else:
        restored = dict(originals[0], qty=1)
        if is_commander:
            mainboard.insert(0, restored)
        else:
            mainboard.append(restored)
    _write_deck(deck_file_path, deck)
    return True, f"Restored 1x {card_name}."


def _write_deck(file_path, deck_data):
    lines = []
    for card in deck_data.get("mainboard", []):
        tags = f" {card['tags']}" if card.get("tags") else ""
        lines.append(f"{card['qty']} {card['name']} ({card['set']}) {card['number']}{tags}")
    if deck_data.get("sideboard"):
        lines.append("SIDEBOARD:")
        for card in deck_data["sideboard"]:
            tags = f" {card['tags']}" if card.get("tags") else ""
            lines.append(f"{card['qty']} {card['name']} ({card['set']}) {card['number']}{tags}")
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines) + "\n")

def bulk_add_cards(deck_file_path, cards_text):
    """Parses a text block and adds them to the deck. 
    Skips Scryfall entirely if lines are already perfectly formatted."""
    if not cards_text or not cards_text.strip():
        return False, "No cards provided."
    
    deck_data = parser.parse_deck(deck_file_path)
    lines = cards_text.strip().split('\n')
    added = 0
    errors = []
    
    headers = {"User-Agent": SCRYFALL_USER_AGENT}
    
    # Regex to catch perfect format: "1 Sol Ring (C19) 112" or "1 Sol Ring (C19) 112 *F*"
    perfect_format_re = re.compile(r'^(\d+)\s+(.+?)\s+\(([A-Za-z0-9]+)\)\s+([A-Za-z0-9★a-z\-]+)(?:\s+(.+))?$')
    # Fallback regex for lazy format: "1 Sol Ring"
    loose_format_re = re.compile(r'^(\d+)\s+(.+)$')
    
    for line in lines:
        line = line.strip()
        if not line: continue
        
        # 1. TRY PERFECT FORMAT (Instant, No API Call)
        perfect_match = perfect_format_re.match(line)
        if perfect_match:
            qty = int(perfect_match.group(1))
            name = perfect_match.group(2)
            set_code = perfect_match.group(3).upper()
            number = perfect_match.group(4)
            tags = perfect_match.group(5)
            
            found = False
            for card in deck_data["mainboard"]:
                if card["name"].lower() == name.lower():
                    card["qty"] += qty
                    found = True
                    break
            
            if not found:
                deck_data["mainboard"].append({
                    "qty": qty, "name": name, 
                    "set": set_code, "number": number, "tags": tags
                })
            added += qty
            
        # 2. FALLBACK TO SCRYFALL API
        else:
            match = loose_format_re.match(line)
            if match:
                qty = int(match.group(1))
                name = match.group(2)
            else:
                qty = 1
                name = line
                
            time.sleep(0.1) # Rate limit delay ONLY applied for incomplete lines
            
            resp = requests.get(f"{SCRYFALL_API_BASE}/cards/named?fuzzy={requests.utils.quote(name)}", headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                found = False
                for card in deck_data["mainboard"]:
                    if card["name"].lower() == data["name"].lower():
                        card["qty"] += qty
                        found = True
                        break
                if not found:
                    deck_data["mainboard"].append({
                        "qty": qty, "name": data["name"], 
                        "set": data["set"].upper(), "number": data["collector_number"], "tags": None
                    })
                added += qty
            else:
                errors.append(name)
                
    _write_deck(deck_file_path, deck_data)
    
    msg = f"Successfully added {added} cards."
    if errors:
        msg += f" Failed to find: {', '.join(errors)}"
    return True, msg

def remove_card_from_deck(deck_file_path, card_name):
    deck_data = parser.parse_deck(deck_file_path)
    for card in deck_data["mainboard"]:
        if card["name"].lower() == card_name.lower():
            if card["qty"] > 1:
                card["qty"] -= 1
            else:
                deck_data["mainboard"].remove(card)
            _write_deck(deck_file_path, deck_data)
            return True, f"Removed 1x {card_name}."
    return False, f"Card '{card_name}' not in deck."

def remove_all_cards(deck_file_path):
    """Wipes the deck text file clean."""
    _write_deck(deck_file_path, {"mainboard": [], "sideboard": []})
    return True, "All cards removed from deck."

def change_commander(deck_file_path, new_commander_name):
    if not new_commander_name: return False, "Commander name cannot be empty."
    
    deck_data = parser.parse_deck(deck_file_path)
    headers = {"User-Agent": SCRYFALL_USER_AGENT}
    resp = requests.get(f"{SCRYFALL_API_BASE}/cards/named?fuzzy={requests.utils.quote(new_commander_name)}", headers=headers)
    
    if resp.status_code == 200:
        data = resp.json()
        new_cmd = {
            "qty": 1, "name": data["name"], 
            "set": data["set"].upper(), "number": data["collector_number"], "tags": None
        }
        if deck_data["mainboard"]:
            old_cmd_name = deck_data["mainboard"][0]["name"]
            deck_data["mainboard"][0] = new_cmd
            _write_deck(deck_file_path, deck_data)
            return True, f"Changed commander from {old_cmd_name} to {data['name']}."
        else:
            deck_data["mainboard"].insert(0, new_cmd)
            _write_deck(deck_file_path, deck_data)
            return True, f"Set commander to {data['name']}."
            
    return False, f"Commander '{new_commander_name}' not found on Scryfall."

def create_new_deck(deck_name, commander_name, deck_id=None):
    if not isinstance(deck_name, str) or not isinstance(commander_name, str) or not deck_name.strip() or not commander_name.strip():
        return False, "Deck name and commander are required."
    if len(deck_name) > 120 or len(commander_name) > 200:
        return False, "Deck or commander name is too long."
    deck_id = deck_id or new_deck_id()
    try:
        response = requests.get(f"{SCRYFALL_API_BASE}/cards/named", params={'fuzzy': commander_name},
                                headers={'User-Agent': SCRYFALL_USER_AGENT, 'Accept': 'application/json'},
                                timeout=10)
        if response.status_code == 404:
            return False, f"Could not find commander '{commander_name}' on Scryfall."
        response.raise_for_status()
        data = response.json()
        card_line = f"1 {data['name']} ({data['set'].upper()}) {data['collector_number']}\n"
    except (requests.RequestException, ValueError, KeyError):
        return False, "Could not load commander data. Try again."
    return _save_new_deck(deck_name, deck_id, card_line, 'Initial commit: Create deck and add commander')


def _save_new_deck(deck_name, deck_id, contents, commit_message):
    if not is_deck_id(deck_id):
        return False, "Invalid deck ID."
    destination = Path(DECK_REPO_PATH) / deck_id
    if destination.exists() or destination.is_symlink():
        return False, "A deck with that ID already exists."
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='.new-deck-', dir=DECK_REPO_PATH) as temporary:
            path = Path(temporary) / 'repo'
            with git_manager.git.Repo.init(path, initial_branch='main') as repo:
                with repo.config_writer() as config:
                    config.set_value('user', 'name', 'Git Deck Manager')
                    config.set_value('user', 'email', 'deck-manager@localhost')
                (path / 'deck.txt').write_text(contents, encoding='utf-8')
                (path / 'meta.json').write_text(json.dumps({'name': deck_name}, indent=4), encoding='utf-8')
                repo.index.add(['deck.txt', 'meta.json'])
                repo.index.commit(commit_message)
            # GitPython can keep a Git subprocess open with this directory as its cwd.
            path.rename(destination)
    except (OSError, git_manager.git.GitError):
        logging.getLogger(__name__).exception('Could not initialize deck %s', deck_id)
        return False, "Unable to initialize the deck repository."
    return True, f"Saved deck '{deck_name}'."

def get_card_autocomplete(query):
    if not query or len(query) < 3: return []
    headers = {"User-Agent": SCRYFALL_USER_AGENT}
    try:
        url = f"{SCRYFALL_API_BASE}/cards/autocomplete?q={requests.utils.quote(query)}"
        resp = requests.get(url, headers=headers)
        if resp.status_code == 200: return resp.json().get("data", [])
    except Exception: pass
    return []

def import_deck(deck_name, contents):
    if not contents or not deck_name:
        return False, "Deck name and file contents are required."
    
    try:
        _, content_string = contents.split(',', 1)
        decoded = base64.b64decode(content_string).decode('utf-8')
    except (ValueError, TypeError):
        return False, "Failed to decode uploaded deck."
    return _save_new_deck(deck_name, new_deck_id(), decoded, 'Initial commit: Import deck from file')

