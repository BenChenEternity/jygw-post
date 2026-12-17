
import pytest

from xiumi_writer.config import parse_template_url


def test_template_url_accepts_exact_xiumi_editor():
    assert parse_template_url('https://xiumi.us/studio/v5#/paper/for/724511023/cube/0') == (724511023, 0)


@pytest.mark.parametrize('url', [
    'https://xiumi.us.evil.test/studio/v5#/paper/for/1/cube/0',
    'https://evil.test/?x=xiumi.us',
    'https://user:password@xiumi.us/studio/v5#/paper/for/1/cube/0',
    'http://xiumi.us/studio/v5#/paper/for/1/cube/0',
    'https://xiumi.us/studio/v5#/paper/for/new/cube/0',
    'https://xiumi.us:444/studio/v5#/paper/for/1/cube/0',
])
def test_template_url_rejects_other_origins_and_invalid_routes(url):
    with pytest.raises(ValueError):
        parse_template_url(url)
