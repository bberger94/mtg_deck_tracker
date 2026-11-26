import os
import json
import time
import requests
from urllib.parse import quote, urlencode
from config import SCRYFALL_API_BASE, SCRYFALL_DELAY, SCRYFALL_USER_AGENT

CACHE_FILE = os.getenv("MTG_CARD_CACHE", "cache.json")

def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                return json.loads(content) if content else {}
        except (json.JSONDecodeError, IOError):
            return {}
    return {}

def save_cache(cache_data):
    with open(CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(cache_data, f, indent=4)

def get_card_info(card_name, set_code, collector_number):
    """Return display data and marketplace IDs verified against the exact printing."""
    cache = load_cache()
    cache_key = f"{set_code.lower()}_{collector_number.lower()}"
    cached = cache.get(cache_key, {})
    # Earlier lookups lowercased composite List numbers (e.g. MH1-164),
    # producing 404s and caching a name fallback instead of the List printing.
    required_version = 2 if set_code.casefold() == 'plst' else 1
    if cached.get('printing_lookup_version', 0) >= required_version:
        return dict(cached, type_line=cached.get('type_line', 'Unknown'))

    headers = {"User-Agent": SCRYFALL_USER_AGENT, "Accept": "application/json"}
    clean_col = collector_number.split()[0].replace("★", "")
    card_data = dict(cached) if cached else {
        "image_uri": None, "type_line": "Unknown", "cmc": 0.0, "scryfall_uri": ""}
    # Legacy and name-fallback records have no verified marketplace identity.
    card_data.update(tcgplayer_id=None, tcgplayer_etched_id=None, exact_printing=False)

    def fetch(url):
        try:
            return requests.get(url, headers=headers, timeout=10)
        finally:
            time.sleep(SCRYFALL_DELAY)

    try:
        url = f"{SCRYFALL_API_BASE}/cards/{quote(set_code.lower(), safe='')}/{quote(clean_col, safe='')}"
        response = fetch(url)
        if response.status_code == 200:
            data = response.json()
            exact = (data.get('set', '').casefold() == set_code.casefold() and
                     data.get('collector_number', '').casefold() == clean_col.casefold())
        elif response.status_code == 404:
            response = fetch(f"{SCRYFALL_API_BASE}/cards/named?{urlencode({'exact': card_name})}")
            if response.status_code != 200:
                return card_data
            data, exact = response.json(), False
        else:
            # Do not permanently cache outages, rate limits, or access failures.
            return card_data

        card_data.update(
            type_line=data.get('type_line', 'Unknown'),
            cmc=float(data.get('cmc', 0.0)),
            scryfall_uri=data.get('scryfall_uri', ''),
            exact_printing=exact,
            printing_lookup_version=2,
        )
        images = data.get('image_uris') or (data.get('card_faces') or [{}])[0].get('image_uris', {})
        card_data['image_uri'] = images.get('normal')
        if exact:
            for field in ('tcgplayer_id', 'tcgplayer_etched_id'):
                value = data.get(field)
                card_data[field] = value if type(value) is int and value > 0 else None
        cache[cache_key] = card_data
        save_cache(cache)
    except (requests.RequestException, ValueError, TypeError):
        # Keep cached display data usable and allow a later request to retry.
        return card_data
    return card_data


def get_tcgplayer_product(card_name, set_code, collector_number, etched=False):
    """Resolve an exact product ID and URL, or a marked manual-search fallback."""
    info = get_card_info(card_name, set_code, collector_number)
    field = 'tcgplayer_etched_id' if etched else 'tcgplayer_id'
    product_id = info.get(field) if info.get('exact_printing') else None
    search = urlencode({'q': f'{card_name} {set_code} {collector_number}'})
    return {
        'product_id': product_id,
        'exact': bool(product_id),
        'url': (f'https://www.tcgplayer.com/product/{product_id}' if product_id else
                f'https://www.tcgplayer.com/search/magic/product?{search}'),
    }


def get_primary_type(type_line):
    tl = type_line.lower()
    if "planeswalker" in tl: return "Planeswalkers"
    if "creature" in tl: return "Creatures"
    if "sorcery" in tl: return "Sorceries"
    if "instant" in tl: return "Instants"
    if "land" in tl: return "Lands"
    if "artifact" in tl: return "Artifacts"
    if "enchantment" in tl: return "Enchantments"
    return "Other"
