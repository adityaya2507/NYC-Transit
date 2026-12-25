"""Bounded reads for provider responses (MU-10): a misbehaving or compromised
upstream must not be able to exhaust the single worker's memory."""

MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_FEED_BYTES = 16 * 1024 * 1024
MAX_ZIP_BYTES = 150 * 1024 * 1024


class ResponseTooLarge(ValueError):
    pass


def read_capped(response, cap=MAX_JSON_BYTES):
    data = response.read(cap + 1)
    if len(data) > cap:
        raise ResponseTooLarge(f"provider response over {cap} bytes")
    return data
