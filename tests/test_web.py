"""No network, credentials or model access needed for rendering tests."""
from pathlib import Path
import json
import sys

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'web'))
import shared_text
from render import render


def test_previews_and_links_use_the_project_config():
    bundle = shared_text.decode((ROOT / 'config' / 'fixed-text.json').read_bytes())
    html = render(bundle)
    soup = BeautifulSoup(html, 'html.parser')
    assert soup.select_one('#fixedInfo a')['href'] == shared_text.EDIT_URL
    assert shared_text.URL.endswith('/main/config/fixed-text.json')
    assert html.index('id="fixedInfo"') < html.index('id="drop"') < html.index('id="modules"')
    assert len(bundle['templates']) == 10
    assert bundle['revision'] in html
    assert '__SERVICE_TOKEN__' not in html
    assert 'guestRows' not in html
    assert [n['value'] for n in soup.select('input[name="agent"]')] == ['codex', 'workbuddy']
    assert soup.select_one('input[name="agent"][checked]')['value'] == 'codex'
    assert html.index('name="agent"') < html.index('id="drop"')


def test_config_text_cannot_insert_scripts():
    data = json.loads((ROOT / shared_text.FILE).read_bytes())
    data['版式']['阅·力预告']['编者按'] = ['</script><script>unexpected()</script>']
    html = render(shared_text.decode(json.dumps(data).encode()))
    assert '</script><script>unexpected' not in html
    assert len(BeautifulSoup(html, 'html.parser').select('script')) == 1


def test_generated_page_uses_only_the_local_service_token():
    page = render(shared_text.decode((ROOT / shared_text.FILE).read_bytes()), 'local-test-token')
    assert page.count('local-test-token') == 1
    assert 'id="refreshText"' in page
