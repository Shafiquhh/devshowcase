"""Tests for database resilience middleware and health check endpoint."""
from unittest.mock import patch

from django.db import OperationalError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from showcase.middleware import DatabaseResilienceMiddleware


class HealthCheckTest(TestCase):
    def test_health_check_ok(self):
        response = self.client.get('/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'database': 'connected'})

    def test_health_check_returns_503_when_db_down(self):
        with patch('showcase.urls.connections') as mock_connections:
            mock_connections.__getitem__.return_value.cursor.side_effect = OperationalError('db down')
            response = self.client.get('/health/')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'unavailable', 'database': 'disconnected'})


class DatabaseResilienceMiddlewareTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_get_retries_once_and_recovers_on_transient_error(self):
        calls = {'count': 0}

        def get_response(_request):
            calls['count'] += 1
            if calls['count'] == 1:
                raise OperationalError('waking up')
            return HttpResponse('ok', status=200)

        middleware = DatabaseResilienceMiddleware(get_response)
        with patch('showcase.middleware.time.sleep') as mock_sleep:
            response = middleware(self.factory.get('/'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(calls['count'], 2)
        mock_sleep.assert_called_once_with(0.5)

    def test_get_returns_503_when_db_stays_down(self):
        def get_response(_request):
            raise OperationalError('db paused')

        middleware = DatabaseResilienceMiddleware(get_response)
        with patch('showcase.middleware.time.sleep') as mock_sleep:
            response = middleware(self.factory.get('/'))

        self.assertEqual(response.status_code, 503)
        self.assertIn(b'Database is waking up', response.content)
        mock_sleep.assert_called_once_with(0.5)

    def test_process_exception_returns_503_on_operational_error(self):
        middleware = DatabaseResilienceMiddleware(lambda req: HttpResponse('ok'))
        response = middleware.process_exception(self.factory.get('/'), OperationalError('view error'))
        self.assertIsNotNone(response)
        self.assertEqual(response.status_code, 503)
        self.assertIn(b'Database is waking up', response.content)
