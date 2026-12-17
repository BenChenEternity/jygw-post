import hashlib
import pytest

from xiumi_writer.uploads import plan_uploads


def blocks(tmp_path):
    a, b = tmp_path / 'a.jpg', tmp_path / 'b.jpg'
    a.write_bytes(b'one')
    b.write_bytes(b'two')
    return [{'kind': 'image', 'path': str(a)}, {'kind': 'image', 'path': str(b)},
            {'kind': 'image', 'path': str(b)}]


def test_reuse_library_images_and_deduplicate_occurrences(tmp_path):
    images = blocks(tmp_path)
    library = [{'hash_value': hashlib.md5(b'one').hexdigest(), 'asset_id': 1,
                'target_uri': '//img.xiumi.us/one.jpg'}]
    existing, pending = plan_uploads(images, library, used=299, maximum=300)
    assert existing[images[0]['path']] == 'https://img.xiumi.us/one.jpg'
    assert [b['path'] for b in pending] == [images[1]['path']]


def test_quota_error_precedes_any_new_upload(tmp_path):
    with pytest.raises(ValueError, match='至少.*2'):
        plan_uploads(blocks(tmp_path), [], used=300, maximum=300)
