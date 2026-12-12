"""Middleware for graceful handling of transient database wake-ups and outages."""
import logging
import time

from django.db import OperationalError, connections
from django.http import HttpResponse
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def _render_unavailable():
    """Render a standalone 503 page without invoking DB-dependent context processors."""
    try:
        html = render_to_string('503.html')
    except Exception:
        html = (
            '<!doctype html><html><body style="font-family:sans-serif;text-align:center;padding:4rem;">'
            '<h1>Service Temporarily Unavailable</h1>'
            '<p>The database is waking up. Please refresh the page in a few seconds.</p>'
            '</body></html>'
        )
    return HttpResponse(html, status=503)


class DatabaseResilienceMiddleware:
    """Retry idempotent requests once on transient OperationalError and return 503 if still down."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except OperationalError as exc:
            if request.method in ('GET', 'HEAD'):
                logger.warning('Transient database error on %s %s, retrying once: %s', request.method, request.path, exc)
                connections.close_all()
                time.sleep(0.5)
                try:
                    return self.get_response(request)
                except OperationalError as retry_exc:
                    logger.error('Database still unavailable after retry on %s: %s', request.path, retry_exc)
                    return _render_unavailable()
            logger.error('Database unavailable on %s %s: %s', request.method, request.path, exc)
            return _render_unavailable()

    def process_exception(self, request, exception):
        """Catch view-level OperationalError before Django converts it into a 500 response."""
        if isinstance(exception, OperationalError):
            logger.error('View-level database error on %s %s: %s', request.method, request.path, exception)
            connections.close_all()
            return _render_unavailable()
        return None
