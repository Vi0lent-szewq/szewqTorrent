from szewqtorrent.settings import Settings
from szewqtorrent.utils import eta_seconds, extract_magnet, fmt_eta, fmt_ratio, fmt_size, fmt_speed


def test_fmt_size():
    assert fmt_size(0) == "0 B"
    assert fmt_size(1023) == "1023 B"
    assert fmt_size(1024) == "1.00 KB"
    assert fmt_size(1536 * 1024) == "1.50 MB"
    assert fmt_size(150 * 1024 ** 3) == "150.0 GB"
    assert fmt_size(-1) == "-"


def test_fmt_speed_and_eta():
    assert fmt_speed(0) == ""
    assert fmt_speed(2048) == "2.00 KB/s"
    assert fmt_eta(None) == "∞"
    assert fmt_eta(0) == "0s"
    assert fmt_eta(59) == "59s"
    assert fmt_eta(61) == "1m 1s"
    assert fmt_eta(3700) == "1h 1m"
    assert fmt_eta(90000) == "1d 1h"
    assert fmt_ratio(float("inf")) == "∞"
    assert fmt_ratio(1.234) == "1.23"
    assert eta_seconds(100, 50, 10) == 5
    assert eta_seconds(100, 100, 0) == 0
    assert eta_seconds(100, 50, 0) is None


def test_extract_magnet():
    m = "magnet:?xt=urn:btih:" + "a" * 40 + "&dn=x"
    assert extract_magnet("hola " + m + " adios") == m
    assert extract_magnet("A" * 40) == "magnet:?xt=urn:btih:" + "A" * 40
    assert extract_magnet("b" * 64).startswith("magnet:?xt=urn:btmh:1220")
    assert extract_magnet("nada aqui") is None
    assert extract_magnet("") is None


def test_settings_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    s = Settings(download_dir="/x", listen_port=12345, ratio_limit=2.5, enable_dht=False)
    s.save(p)
    s2 = Settings.load(p)
    assert s2 == s


def test_settings_invalid(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"listen_port": "abc", "enable_dht": 3, "encryption": 9, "max_connections": -5, "ratio_limit": 1}')
    s = Settings.load(str(p))
    d = Settings()
    assert s.listen_port == d.listen_port
    assert s.enable_dht is True
    assert s.encryption == 1
    assert s.max_connections == d.max_connections
    assert s.ratio_limit == 1.0
    p.write_text("not json")
    assert Settings.load(str(p)).max_connections == d.max_connections
