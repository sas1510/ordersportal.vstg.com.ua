import ast
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .invoice_errors import missing_main_contract_error, MAIN_CONTRACT_MESSAGE


class InvoicePublicErrorTests(SimpleTestCase):
    def handler(self, result=None, error=None):
        tree = ast.parse(Path(__file__).with_name('views.py').read_text())
        handler = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'create_invoice_v2')
        handler.decorator_list = []
        send = Mock(return_value=result, side_effect=error)
        notify = Mock()
        namespace = {'Response': Response, 'status': status, 'send_to_1c': send,
            'missing_main_contract_error': missing_main_contract_error, 'logger': Mock(),
            'finance_access_denied_response': lambda request: None,
            'get_maintenance_json_response': lambda: None,
            '_invoice_related_contractors': lambda request: ('requester', [], {'contractor'}),
            '_notify_main_manager_about_invoice': notify}
        exec(compile(ast.Module(body=[handler], type_ignores=[]), '<invoice-handler>', 'exec'), namespace)
        request = SimpleNamespace(data={'ContractorGUID': 'contractor', 'AdvanceContractGUID': 'advance'})
        return namespace['create_invoice_v2'](request), send, notify

    def test_upstream_http_404_returns_safe_business_error(self):
        error = ValidationError({'status_code':404, 'response_text':json.dumps({'success':False,'error':'Не знайдено основний договір','code':404})})
        response, send, notify = self.handler(error=error)
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.data, {'success':False,'code':'main_contract_not_found','error':MAIN_CONTRACT_MESSAGE})
        self.assertNotIn('1С',response.data['error'])
        self.assertNotIn('details',response.data)
        send.assert_called_once(); notify.assert_not_called()

    def test_business_rejection_in_http_200_has_same_public_error(self):
        response, send, notify = self.handler(result={'success':False,'error':'Не знайдено основний договір','code':404})
        self.assertEqual(response.status_code,400)
        self.assertEqual(response.data['code'],'main_contract_not_found')
        send.assert_called_once(); notify.assert_not_called()

    def test_unrelated_connection_error_keeps_existing_generic_response(self):
        response, _, notify = self.handler(error=RuntimeError('connection unavailable'))
        self.assertEqual(response.status_code,502)
        self.assertNotIn('code',response.data)
        notify.assert_not_called()

    def test_unknown_or_invalid_responses_are_not_exposed_as_approved_messages(self):
        for value in [None, {'response_text':'<html>Internal server details</html>'},
                      {'response_text':'[]'}, {'error':'internal server details'}]:
            self.assertIsNone(missing_main_contract_error(value))
