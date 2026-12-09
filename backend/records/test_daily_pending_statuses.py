from datetime import date, datetime
from django.test import SimpleTestCase
from .dealer_reconciliation import assemble_report
from .daily_portal_movements import movement_summary

class DailyPendingStatusTests(SimpleTestCase):
    def report(self, start):
        states = [('refused', '91618BA8D8C91242425CCC244564E77B', 11),
                  ('measurement', 'B39646D7043933E945715ED8D9452F32', 13),
                  ('new', 'A8AE1CFA97BAD3774296494E88BE7F1A', 2),
                  ('processing', 'A267AAA90D55301D4E455425612DA59E', 3)]
        apps = [{'ApplicationGUID': name, 'ApplicationNumber': name, 'DealerGUID': 'D1',
                 'ApplicationDate': datetime(2026,12,1,12), 'Constructions': qty,
                 'StateGUID': bytes.fromhex(state), 'AuthorGUID': 'D1',
                 'AuthorType': bytes.fromhex('0000007A'), 'Posted': b'\x01'}
                for name,state,qty in states]
        seed = {'calls': {}, 'additional_dealers': [], 'sources': {}, 'registered': [], 'old_accounts': [], 'reviewed_at': '2026-12-02'}
        dealers = [{'DealerGUID': 'D1', 'DealerName': 'Dealer', 'ReportGroup': 'Region', 'FolderPath': 'Path'}]
        return assemble_report(dealers, [], [], apps, seed, start, date(2026,12,2), date(2026,9,2), daily=True)

    def test_refusal_and_measurement_are_excluded_from_carryover_list_and_counts(self):
        report = self.report(date(2026,12,2))
        self.assertEqual({app['number'] for app in report['previousDayPendingApplications']}, {'new','processing'})
        self.assertEqual(movement_summary(report)['previousDayPending'], {'applications':2, 'applicationConstructions':5})

    def test_excluded_carryover_statuses_remain_in_period_application_totals(self):
        report = self.report(date(2026,12,1))
        self.assertEqual(report['totals']['applications'],4)
        self.assertEqual(report['totals']['applicationConstructions'],29)
