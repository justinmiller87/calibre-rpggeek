#!/usr/bin/env python
# vim:fileencoding=UTF-8:ts=4:sw=4:sta:et:sts=4:ai
from __future__ import (unicode_literals, division, absolute_import,
                        print_function)

__license__   = 'GPL v3'
__copyright__ = '2026, Justin Miller'
__docformat__ = 'restructuredtext en'

import json
import subprocess
import time
import threading
from datetime import datetime
from queue import Empty, Queue
from urllib.parse import quote_plus

try:
    from xml.etree import cElementTree as ET
except ImportError:
    from xml.etree import ElementTree as ET

try:
    from PyQt5.Qt import QWidget, QVBoxLayout, QLabel, QLineEdit
except ImportError:
    from PyQt4.Qt import QWidget, QVBoxLayout, QLabel, QLineEdit

from calibre.ebooks.metadata.sources.base import Source
from calibre.ebooks.metadata.book.base import Metadata

# Default application key — users can override in plugin settings.
# Apply for your own key at: https://boardgamegeek.com/using_the_xml_api
_DEFAULT_APP_KEY = ''


class ConfigWidget(QWidget):
    def __init__(self, plugin):
        QWidget.__init__(self)
        self.plugin = plugin

        try:
            from PyQt5.Qt import QFormLayout
        except ImportError:
            from PyQt4.Qt import QFormLayout

        outer = QVBoxLayout(self)
        outer.addWidget(QLabel(
            'RPGGeek / BoardGameGeek login credentials and application key.\n'
            'Apply for a key at: boardgamegeek.com/using_the_xml_api',
            self
        ))

        form = QFormLayout()
        outer.addLayout(form)

        self.username = QLineEdit(self)
        self.username.setText(plugin.prefs.get('username', ''))
        self.username.setPlaceholderText('Your BGG/RPGGeek username')
        form.addRow('Username:', self.username)

        self.password = QLineEdit(self)
        self.password.setText(plugin.prefs.get('password', ''))
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow('Password:', self.password)

        self.app_key = QLineEdit(self)
        self.app_key.setText(plugin.prefs.get('app_key', ''))
        self.app_key.setPlaceholderText('Leave blank to use the built-in key')
        self.app_key.setEchoMode(QLineEdit.Password)
        form.addRow('Application Key:', self.app_key)

        outer.addStretch(1)

    def save_settings(self):
        self.plugin.prefs['username'] = self.username.text().strip()
        self.plugin.prefs['password'] = self.password.text().strip()
        self.plugin.prefs['app_key']  = self.app_key.text().strip()
        RPGGeekSource._token_cache.pop(self.plugin.prefs.get('username', ''), None)


class RPGGeekSource(Source):
    name = 'RPGGeek'
    description = 'Downloads metadata and covers from RPGGeek and BoardGameGeek via the BGG XML API.'
    author = 'Justin Miller'
    version = (1, 0, 0)
    minimum_calibre_version = (5, 0, 0)

    capabilities = frozenset(['identify', 'cover'])
    touched_fields = frozenset([
        'title', 'authors', 'tags', 'pubdate', 'comments',
        'publisher', 'identifier:rpggeek',
    ])

    has_html_comments = False
    supports_gzip_transfer_encoding = True

    BGG_API      = 'https://boardgamegeek.com/xmlapi2'
    LOGIN_URL    = 'https://boardgamegeek.com/login/api/v1'
    SEARCH_TYPES = 'rpgitem,boardgame'
    MAX_RESULTS  = 5
    MIN_DELAY    = 2.0

    _last_request = 0.0
    _lock         = threading.Lock()
    _token_cache  = {}

    # ------------------------------------------------------------------
    # Calibre plugin config
    # ------------------------------------------------------------------

    def is_customizable(self):
        return True

    def config_widget(self):
        return ConfigWidget(self)

    def save_settings(self, config_widget):
        config_widget.save_settings()

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def _app_key(self):
        return self.prefs.get('app_key', '').strip() or _DEFAULT_APP_KEY

    def _login(self, log):
        """Login and return session cookie dict; cached for ~50 min."""
        username = self.prefs.get('username', '').strip()
        password = self.prefs.get('password', '').strip()
        if not username or not password:
            return {}

        cached = RPGGeekSource._token_cache.get(username, {})
        if cached and cached.get('expires', 0) > time.time():
            return cached

        payload = json.dumps({'credentials': {'username': username, 'password': password}}).encode()
        cmd = [
            'curl', '-si', '-X', 'POST', self.LOGIN_URL,
            '-H', 'Content-Type: application/json',
            '-A', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            '--data-binary', '@-', '--max-time', '30',
        ]
        try:
            raw = subprocess.check_output(cmd, input=payload, stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            log.warn('BGG login failed')
            return {}

        cookies = {}
        for line in raw.decode('utf-8', errors='replace').splitlines():
            if line.lower().startswith('set-cookie:'):
                part = line.split(':', 1)[1].strip().split(';')[0]
                if '=' in part:
                    name, val = part.split('=', 1)
                    if val and val.lower() != 'deleted':
                        cookies[name.strip()] = val.strip()

        if cookies:
            RPGGeekSource._token_cache[username] = dict(cookies, expires=time.time() + 3000)
        return cookies

    # ------------------------------------------------------------------
    # HTTP
    # ------------------------------------------------------------------

    def _fetch(self, url, log, timeout=30):
        with RPGGeekSource._lock:
            wait = RPGGeekSource.MIN_DELAY - (time.time() - RPGGeekSource._last_request)
            if wait > 0:
                time.sleep(wait)
            RPGGeekSource._last_request = time.time()

        session  = self._login(log)
        app_key  = self._app_key()

        cookie_parts = ['%s=%s' % (k, session[k])
                        for k in ('bggusername', 'bggpassword', 'SessionID')
                        if session.get(k)]

        cmd = [
            'curl', '-sL',
            '-A', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            '-H', 'Accept: application/xml,text/xml,*/*;q=0.9',
            '-H', 'Accept-Language: en-US,en;q=0.9',
            '--compressed', '--max-time', str(timeout),
            '-w', '\n---STATUS:%{http_code}---',
        ]
        if cookie_parts:
            cmd += ['-H', 'Cookie: ' + '; '.join(cookie_parts)]
        if app_key:
            cmd += ['-H', 'Authorization: Bearer ' + app_key]
        cmd.append(url)

        try:
            raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
        except subprocess.CalledProcessError as e:
            log.warn('curl error fetching %s: %s' % (url, e))
            return None

        marker = b'\n---STATUS:'
        if marker in raw:
            body, status_part = raw.rsplit(marker, 1)
            status = status_part.rstrip(b'---').decode('ascii', errors='replace').strip()
            if status == '200':
                return body if body else None
            log.warn('HTTP %s from %s' % (status, url))
            return None
        return raw if raw else None

    def _api_get(self, url, log, timeout=30, retries=3):
        for attempt in range(retries):
            raw = self._fetch(url, log, timeout)
            if not raw:
                return None
            try:
                root = ET.fromstring(raw)
            except ET.ParseError as exc:
                log.warn('XML parse error from %s: %s' % (url, exc))
                return None
            if root.tag == 'message':
                delay = 5 * (attempt + 1)
                log('BGG is processing; retrying in %ds…' % delay)
                time.sleep(delay)
                continue
            return root
        return None

    # ------------------------------------------------------------------
    # Cover cache
    # ------------------------------------------------------------------

    def _cache_cover(self, bgg_id, url):
        if not hasattr(self, '_cover_cache'):
            self._cover_cache = {}
        self._cover_cache[str(bgg_id)] = url

    def _get_cached_cover(self, identifiers):
        cache = getattr(self, '_cover_cache', {})
        bgg_id = identifiers.get('rpggeek') or identifiers.get('bgg')
        return cache.get(str(bgg_id)) if bgg_id else None

    # ------------------------------------------------------------------
    # Calibre Source interface
    # ------------------------------------------------------------------

    def identify(self, log, result_queue, abort, title=None, authors=None,
                 identifiers={}, timeout=30):
        bgg_id = identifiers.get('rpggeek') or identifiers.get('bgg')

        if bgg_id:
            candidate_ids = [str(bgg_id)]
        else:
            if not title:
                return
            url = '{base}/search?query={q}&type={t}'.format(
                base=self.BGG_API,
                q=quote_plus(title.strip()),
                t=self.SEARCH_TYPES,
            )
            root = self._api_get(url, log, timeout)
            if root is None:
                return
            candidate_ids = [item.get('id') for item in root.findall('item')][:self.MAX_RESULTS]
            if not candidate_ids:
                log('No BGG results for: ' + title)
                return

        for cid in candidate_ids:
            if abort.is_set():
                return
            url = '{base}/thing?id={id}&stats=1'.format(base=self.BGG_API, id=cid)
            root = self._api_get(url, log, timeout)
            if root is None:
                continue
            for item_el in root.findall('item'):
                mi = self._parse_item(item_el, log)
                if mi is not None:
                    result_queue.put(mi)

    def download_cover(self, log, result_queue, abort, title=None, authors=None,
                       identifiers={}, timeout=30, get_best_cover=False):
        cover_url = self._get_cached_cover(identifiers)
        if cover_url is None:
            rq = Queue()
            self.identify(log, rq, abort, title=title, authors=authors,
                          identifiers=identifiers, timeout=timeout)
            try:
                mi = rq.get_nowait()
                cover_url = self._get_cached_cover(mi.identifiers)
            except Empty:
                pass

        if not cover_url:
            log('No cover URL found')
            return
        if abort.is_set():
            return

        session = self._login(log)
        cookie_parts = ['%s=%s' % (k, session[k])
                        for k in ('bggusername', 'bggpassword', 'SessionID')
                        if session.get(k)]
        cmd = ['curl', '-sL', '-A', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
               '--max-time', str(timeout)]
        if cookie_parts:
            cmd += ['-H', 'Cookie: ' + '; '.join(cookie_parts)]
        cmd.append(cover_url)
        try:
            cdata = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
            if cdata:
                result_queue.put((self, cdata))
        except subprocess.CalledProcessError as e:
            log.warn('Cover download failed: ' + str(e))

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    def _parse_item(self, item, log):
        bgg_id    = item.get('id', '')
        item_type = item.get('type', '')

        title = None
        for name_el in item.findall('name'):
            if name_el.get('type') == 'primary':
                title = name_el.get('value')
                break
        if not title:
            all_names = item.findall('name')
            title = all_names[0].get('value', 'Unknown') if all_names else 'Unknown'

        mi = Metadata(title)
        mi.set_identifier('rpggeek', bgg_id)

        year_el = item.find('yearpublished')
        if year_el is not None:
            try:
                mi.pubdate = datetime(int(year_el.get('value', '')), 6, 15)
            except (ValueError, TypeError):
                pass

        desc_el = item.find('description')
        if desc_el is not None and desc_el.text:
            mi.comments = desc_el.text.strip()

        for tag in ('image', 'thumbnail'):
            el = item.find(tag)
            if el is not None and el.text:
                img_url = el.text.strip()
                if img_url.startswith('//'):
                    img_url = 'https:' + img_url
                if img_url:
                    self._cache_cover(bgg_id, img_url)
                    break

        designers, artists, editors, publishers, tags = [], [], [], [], []
        for link in item.findall('link'):
            ltype = link.get('type', '')
            val   = link.get('value', '')
            if not val:
                continue
            if   ltype in ('rpgdesigner',      'boardgamedesigner'):  designers.append(val)
            elif ltype in ('rpgartist',         'boardgameartist'):    artists.append(val)
            elif ltype ==  'rpgeditor':                                editors.append(val)
            elif ltype in ('rpgpublisher',      'boardgamepublisher'): publishers.append(val)
            elif ltype in ('rpgitemcategory',   'boardgamecategory',
                           'boardgamemechanic', 'rpggenre', 'rpgsetting'):
                tags.append(val)

        mi.authors   = (
            ['%s (Designer)' % n for n in designers] +
            ['%s (Artist)'   % n for n in artists]   +
            ['%s (Editor)'   % n for n in editors]
        ) or ['Unknown']
        mi.publisher = publishers[0] if publishers else None
        mi.tags      = tags

        return mi
