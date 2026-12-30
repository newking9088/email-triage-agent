"""Decide which errors are worth retrying."""

import smtplib
import urllib.error

import openai
from langgraph.types import RetryPolicy


class DeliveryUnknownError(Exception):
    """The connection broke during a send, so the server may or may not have the message."""


def is_temporary(error: Exception) -> bool:
    """Report whether trying again could work without anyone changing something."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(400 <= code < 500 for code, _ in error.recipients.values())
    if isinstance(error, smtplib.SMTPResponseException):
        return 400 <= error.smtp_code < 500
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return isinstance(
        error,
        (
            openai.APIConnectionError,  # includes timeouts
            openai.RateLimitError,
            openai.InternalServerError,
            smtplib.SMTPServerDisconnected,
            urllib.error.URLError,
            ConnectionError,
            TimeoutError,
            DeliveryUnknownError,
        ),
    )


RETRY = RetryPolicy(max_attempts=3, initial_interval=1.0, retry_on=is_temporary)
