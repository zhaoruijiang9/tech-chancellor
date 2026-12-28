"""Two public community discovery pages, resolved through existing GitHub intake.

Rank and momentum mean 'worth inspecting', never local value or safe execution.
No page scripts, linked downloads, credentials, or arbitrary URLs are consumed.
"""
import re
import urllib.error
import urllib.request
from html import unescape
from html.parser import HTMLParser

from .capability_invocation import normalize_github_link
from .models import utc_now

SOURCES = {
    'GITHUB_WEEKLY_TRENDING': 'https://github.com/trending?since=weekly',
    'SKILLS_DIRECTORY': 'https://www.skills.sh/',
}
MAX_BYTES = 1048576
MAX_ENTITIES = 40


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []
    def handle_data(self, data):
        self.parts.append(data)


def _text(html):
    parser = _Text(); parser.feed(html)
    return re.sub(r'\s+', ' ', ' '.join(parser.parts)).strip()[:600]


def _source_id(source):
    # The former weekly board now redirects to the directory. Preserve old
    # config files, but never attribute a directory listing to a weekly rank.
    return 'SKILLS_DIRECTORY' if source == 'SKILLS_WEEKLY_TRENDING' else source


def parse_surface(source, html):
    source = _source_id(source)
    url = SOURCES[source]
    rows = []
    if source == 'GITHUB_WEEKLY_TRENDING':
        for article in re.findall(r'<article\b[^>]*>.*?</article>', html, re.S):
            heading = re.search(r'<h2\b[^>]*>.*?</h2>', article, re.S)
            link = re.search(r'href="(/[^"?#]+)"', heading.group() if heading else '')
            if link:
                text = _text(article)
                momentum = re.search(r'([\d,]+) stars this week', text)
                rows.append((link.group(1).strip('/'), text,
                             int(momentum.group(1).replace(',', '')) if momentum else None))
    else:
        # Public skill detail URLs bind owner/repository/skill. Non-GitHub site
        # entries are explicitly excluded; neither badges nor scripts are read.
        for link, body in re.findall(r'<a\b[^>]*href="(/[^"?#]+)"[^>]*>(.*?)</a>', html, re.S):
            parts = unescape(link).strip('/').split('/')
            if len(parts) == 3 and parts[0] != 'site':
                rows.append(('/'.join(parts[:2]), _text(body), None))
    merged = {}
    for name, text, momentum in rows:
        if normalize_github_link('https://github.com/'+name) != name:
            continue
        key = name.lower()
        if key not in merged:
            if len(merged) >= MAX_ENTITIES:
                continue
            merged[key] = {'owner_repo': name, 'source_id': source, 'source_url': url,
                           'source_rank': len(merged)+1, 'signal': text,
                           'weekly_stars_claim': momentum,
                           'domain': 'AI_EXPERIENCE' if source.startswith('SKILLS') else 'GENERAL'}
    if not merged:
        raise ValueError('COMMUNITY_SOURCE_SHAPE_CHANGED')
    return list(merged.values())


class _FixedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if newurl != req.full_url:
            raise ValueError('COMMUNITY_REDIRECT_REJECTED')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_surfaces(config):
    sources = config.get('community_sources', [])
    if not isinstance(sources, list) or not all(isinstance(x, str) for x in sources):
        raise ValueError('FIXED_COMMUNITY_SOURCES_REQUIRED')
    sources = [_source_id(x) for x in sources]
    if (len(sources) > 2 or len(set(sources)) != len(sources)
            or any(source not in SOURCES for source in sources)):
        raise ValueError('FIXED_COMMUNITY_SOURCES_REQUIRED')
    rows, failures = [], []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _FixedRedirect())
    for source in sources:
        try:
            request = urllib.request.Request(SOURCES[source], headers={'User-Agent':'TechChancellor/0.2 public-discovery'})
            with opener.open(request, timeout=20) as response:
                data = response.read(MAX_BYTES+1)
            if len(data) > MAX_BYTES:
                raise ValueError('COMMUNITY_BYTE_BUDGET')
            rows.extend(parse_surface(source, data.decode('utf-8')))
        except (OSError, ValueError, UnicodeError) as error:
            if isinstance(error, urllib.error.HTTPError):
                error.close()
            failures.append({'code':'HTTP_'+str(error.code) if isinstance(error, urllib.error.HTTPError)
                             else str(error) if re.fullmatch(r'COMMUNITY_[A-Z_]+', str(error)) else type(error).__name__,
                             'source':source, 'message':'Public discovery page unavailable or changed'})
    return rows, failures


def resolve_surfaces(config, client, db, hits, run_id):
    rows, failures = fetch_surfaces(config)
    # Round-robin sources so one large board cannot consume every lookup.
    groups = [[r for r in rows if r['source_id'] == _source_id(source)] for source in config.get('community_sources', [])]
    ordered = [group[index] for index in range(MAX_ENTITIES) for group in groups if index < len(group)]
    resolved, lookups = {}, 0
    maximum = max(0, min(int(config.get('community_metadata_cap', 12)), 16))
    for row in ordered:
        name = row['owner_repo']; key = name.lower()
        record = resolved.get(key) or next((h['record'] for h in hits.values()
                    if h['record'].canonical_owner_repo.lower() == key), None) or db.get_repository_by_name(name)
        if record is None:
            if lookups >= maximum:
                row['intake'] = 'METADATA_BUDGET_DEFERRED'; continue
            owner, repository = name.split('/')
            response = client.get_repository(owner, repository); lookups += 1
            if response.failure or not response.items:
                row['intake'] = 'METADATA_UNAVAILABLE'
                failures.append({'code':response.failure.code if response.failure else 'EMPTY_METADATA',
                                 'source':row['source_id'], 'message':name})
                continue
            record = response.items[0]
        resolved[key] = record
        record.last_seen = utc_now()
        row['intake'] = 'OBSERVED'; row['repository_id'] = record.github_repository_id
        row['canonical_owner_repo'] = record.canonical_owner_repo
        domain = row['domain']
        if domain == 'GENERAL' and re.search(r'\b(agent|mcp|claude|codex|llm|context|skills)\b',
                                          record.description+' '+' '.join(record.topics), re.I):
            domain = 'AI_EXPERIENCE'
        provenance = {'source_type':'COMMUNITY', 'source_id':row['source_id'], 'scan_id':run_id,
                      'discovery_lane':'MATURE',
                      'source_query':row['source_url'], 'source_url':row['source_url'],
                      'authority':'COMMUNITY_DISCOVERY_SIGNAL', 'source_rank':row['source_rank'],
                      'signal':row['signal'], 'weekly_stars_claim':row['weekly_stars_claim']}
        hit = hits.setdefault(record.github_repository_id, {'record':record, 'hits':[], 'provenance':[]})
        hit['hits'].append((domain, row['source_url'])); hit['provenance'].append(provenance)
    return rows, failures, lookups
