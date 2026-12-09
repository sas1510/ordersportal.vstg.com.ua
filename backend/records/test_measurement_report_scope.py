from django.test import SimpleTestCase
from unittest.mock import patch
from utils.GuidToBin1C import guid_to_1c_bin
from .dealer_groups import analytics_dealer_rows, filter_report_dealer_group
from .dealer_reconciliation import seed_data

GUID = 'be767ea9-e403-11f1-9cfb-4cd98f08e56d'

class MeasurementReportScopeTests(SimpleTestCase):
    def test_daily_scope_includes_measurement_contractor(self):
        self.assertIn('0X9CFB4CD98F08E56D11F1E403BE767EA9', seed_data()['additional_dealers'])

    @patch('records.dealer_groups.connection')
    def test_measurement_contractor_is_kept_in_dealer_analytics(self, db):
        db.cursor.return_value.__enter__.return_value.fetchall.return_value = [(guid_to_1c_bin(GUID), 'Служебные', None, None)]
        rows = [{'ContractorID': guid_to_1c_bin(GUID)}]
        self.assertEqual(analytics_dealer_rows(rows)[0]['DealerGroup'], 'Дилера')
        self.assertEqual(filter_report_dealer_group(rows, 'Дилера', 'ContractorID'), rows)
        self.assertEqual(filter_report_dealer_group(rows, 'Філіали', 'ContractorID'), [])

    @patch('records.dealer_groups.connection')
    def test_existing_scope_is_never_expanded(self, db):
        db.cursor.return_value.__enter__.return_value.fetchall.return_value = []
        self.assertEqual(analytics_dealer_rows([]), [])
        other = [{'ContractorID': guid_to_1c_bin('11111111-2222-4333-8444-555555555555')}]
        self.assertEqual(analytics_dealer_rows(other), [])
