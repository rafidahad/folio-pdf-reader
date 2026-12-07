"""The newest Folio release, and whether the copy in use is older than it."""
from datetime import datetime
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request

from . import __version__
from .runtime import ROOT

RELEASES = 'https://github.com/rafidahad/folio-pdf-reader/releases'
LATEST = RELEASES + '/latest'


def version(tag):
    """(major, minor, patch) of a release tag such as v0.1.0, or None if it is not one."""
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', tag.strip())
    return tuple(map(int, match.groups())) if match else None


def newer(tag, current=__version__):
    """Whether the release tag is a later release than current."""
    return version(tag) is not None and version(current) is not None and version(tag) > version(current)


def latest_release(timeout=5):
    """(tag, page) of the newest published release. Raises when the releases cannot be reached."""
    # The site redirects this address to the newest release. The API would answer the same
    # question, but allows an unregistered program only a few requests per hour.
    request = urllib.request.Request(LATEST, headers={'User-Agent': f'Folio/{__version__}'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        page = response.url
    tag = re.search(r'/releases/tag/([^/?#]+)', page)
    if not tag:
        raise ValueError(f'No release is published at {page}')
    return urllib.parse.unquote(tag.group(1)), page


def build():
    """(identifier, description) of the files in use. The identifier changes when they are replaced."""
    if not getattr(sys, 'frozen', False):
        return __version__, f'Folio is now version {__version__}.'
    # Every build writes its executable afresh, so the file's time tells one build from the next.
    when = datetime.fromtimestamp(Path(sys.executable).stat().st_mtime)
    return f'{__version__} {when.timestamp():.0f}', f'Folio now runs the build of {when.day} {when:%B %Y}.'


def notes():
    """The changelog entries that describe the newest changes, as plain text."""
    path = ROOT / 'CHANGELOG.md'
    text = path.read_text(encoding='utf-8') if path.is_file() else ''
    for section in re.split(r'^## ', text, flags=re.M)[1:]:
        body = section.partition('\n')[2].strip()
        if body:
            links = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', body)
            return links.replace('**', '').replace('`', '')
    return ''


if __name__ == '__main__':
    try:
        tag, page = latest_release()
    except (OSError, ValueError) as error:
        raise SystemExit(f'The newest release could not be looked up: {error}')
    print(f'{tag} {page}')
