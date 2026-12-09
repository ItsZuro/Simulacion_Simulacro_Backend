"""Optional, best-effort notifications for newly persisted account evaluations."""
import logging
from urllib.parse import urlsplit

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def notify_training(payload: dict) -> None:
    url = settings.N8N_WEBHOOK_URL.strip()
    secret = settings.N8N_WEBHOOK_SECRET
    if not url or not secret:
        return
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
            logger.warning("Training notification skipped: invalid HTTPS webhook")
            return
        # No retries: avoid duplicated Telegram messages after uncertain delivery.
        # No database session, tokens, raw telemetry or AI text leave this service.
        with httpx.Client(timeout=5.0, follow_redirects=False, trust_env=False) as client:
            response = client.post(url, json=payload, headers={"X-CEBE-Webhook-Secret": secret})
            if not response.is_success:
                logger.warning("Training webhook rejected: HTTP %s", response.status_code)
    except Exception:
        # Never log credentials, request bodies or provider exception strings.
        logger.warning("Training webhook delivery failed")
