"""Display-time fixes for recipe source links; stored URLs and evidence hashes are unchanged."""
from urllib.parse import urlsplit, urlunsplit

# https://www.cookbooks.com resets the TLS handshake, while https://cookbooks.com serves the
# same pages (http://www.cookbooks.com itself redirects there). About 72% of the 100k release
# cites this host, so rewrite the host only when a link is shown to the user.
_HOST_REWRITES = {'www.cookbooks.com': 'cookbooks.com'}


def browsable_url(url):
    if not isinstance(url, str) or not url:
        return url
    p = urlsplit(url)
    host = (p.hostname or '').lower()
    if host not in _HOST_REWRITES or p.port or p.username or p.password:
        return url
    return urlunsplit(('https', _HOST_REWRITES[host], p.path, p.query, p.fragment))
