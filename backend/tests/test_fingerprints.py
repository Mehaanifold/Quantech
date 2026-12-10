from quantech.fingerprints import text_sha256


def test_checkout_line_endings_preserve_fingerprint(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_bytes(b"a: 1\nb: 2\n")
    original = text_sha256(path)
    path.write_bytes(b"a: 1\r\nb: 2\r\n")
    assert text_sha256(path) == original
    path.write_bytes(b"a: 2\r\nb: 2\r\n")
    assert text_sha256(path) != original
