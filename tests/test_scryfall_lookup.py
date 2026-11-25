import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import requests
from services import scryfall_cache as sc


class PrintingLookupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for target, value in [('CACHE_FILE', str(Path(temp.name, 'cache.json'))), ('SCRYFALL_DELAY', 0)]:
            patcher = patch.object(sc, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def response(self, status=200, **data):
        return Mock(status_code=status, json=Mock(return_value=data))

    def card(self, **extra):
        return dict(set='mh3', collector_number='458', name='Fanatic of Rhonas',
                    type_line='Creature', **extra)

    def test_exact_ids_cached_and_etched_selected_separately(self):
        with patch.object(sc.requests, 'get', return_value=self.response(**self.card(tcgplayer_id=123, tcgplayer_etched_id=456))) as get:
            regular = sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458')
            etched = sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458', etched=True)
        self.assertEqual(regular, dict(product_id=123, exact=True, url='https://www.tcgplayer.com/product/123'))
        self.assertEqual(etched['product_id'], 456)
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.kwargs['timeout'], 10)

    def test_legacy_record_refreshes_without_losing_unrelated_cache(self):
        sc.save_cache({'mh3_458': {'image_uri': 'old'}, 'other': {'image_uri': 'keep'}})
        with patch.object(sc.requests, 'get', return_value=self.response(**self.card(tcgplayer_id=123))):
            self.assertEqual(sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458')['product_id'], 123)
        self.assertEqual(sc.load_cache()['other']['image_uri'], 'keep')

    def test_name_fallback_never_assigns_marketplace_ids(self):
        with patch.object(sc.requests, 'get', side_effect=[self.response(404), self.response(**self.card(tcgplayer_id=123))]):
            result = sc.get_tcgplayer_product('Fanatic of Rhonas', 'PLST', 'MH3-458')
        self.assertFalse(result['exact'])
        self.assertIsNone(result['product_id'])
        self.assertIn('/search/', result['url'])

    def test_transient_failure_preserves_display_data_and_retries(self):
        sc.save_cache({'mh3_458': {'image_uri': 'old'}})
        with patch.object(sc.requests, 'get', side_effect=[requests.Timeout(), self.response(**self.card(tcgplayer_id=123))]) as get:
            self.assertEqual(sc.get_card_info('Fanatic of Rhonas', 'MH3', '458')['image_uri'], 'old')
            self.assertEqual(sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458')['product_id'], 123)
        self.assertEqual(get.call_count, 2)

    def test_missing_etched_id_does_not_substitute_regular_product(self):
        with patch.object(sc.requests, 'get', return_value=self.response(**self.card(tcgplayer_id=123))):
            self.assertFalse(sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458', etched=True)['exact'])

    def test_mismatched_response_is_not_an_exact_product(self):
        with patch.object(sc.requests, 'get', return_value=self.response(set='mh3', collector_number='152', tcgplayer_id=123)):
            self.assertFalse(sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458')['exact'])

    def test_rate_limit_does_not_trigger_name_fallback_or_cache(self):
        with patch.object(sc.requests, 'get', return_value=self.response(429)) as get:
            self.assertFalse(sc.get_tcgplayer_product('Fanatic of Rhonas', 'MH3', '458')['exact'])
        self.assertEqual(get.call_count, 1)
        self.assertEqual(sc.load_cache(), {})

    def test_list_collector_case_preserved_and_old_fallback_refreshed(self):
        sc.save_cache({'plst_mh1-164': {
            'printing_lookup_version': 1, 'exact_printing': False,
            'tcgplayer_id': None, 'image_uri': 'original-set-image'}})
        data = dict(set='plst', collector_number='MH1-164', name='Force of Vigor',
                    tcgplayer_id=454153)
        with patch.object(sc.requests, 'get', return_value=self.response(**data)) as get:
            product = sc.get_tcgplayer_product('Force of Vigor', 'PLST', 'MH1-164')
            again = sc.get_tcgplayer_product('Force of Vigor', 'PLST', 'MH1-164')
        self.assertEqual(product['product_id'], 454153)
        self.assertTrue(product['exact'])
        self.assertEqual(again, product)
        self.assertEqual(get.call_count, 1)
        self.assertTrue(get.call_args.args[0].endswith('/plst/MH1-164'))

    def test_non_list_letter_suffix_case_is_preserved(self):
        with patch.object(sc.requests, 'get', return_value=self.response(
                set='tst', collector_number='123a', tcgplayer_id=99)) as get:
            self.assertTrue(sc.get_tcgplayer_product('Card', 'TST', '123a')['exact'])
        self.assertTrue(get.call_args.args[0].endswith('/tst/123a'))
