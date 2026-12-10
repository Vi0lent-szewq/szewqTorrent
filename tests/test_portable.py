"""Modo portable: rutas relativas a la app que sobreviven a un cambio de unidad/carpeta."""
import os

from szewqtorrent import paths
from szewqtorrent.engine import Engine
from szewqtorrent.settings import Settings

from test_engine import make_torrent, pump


def test_stored_paths_roundtrip(tmp_path):
    base = str(tmp_path / "usb" / "szewqTorrent")
    inside = os.path.join(base, "Descargas", "Pelis")
    outside = str(tmp_path / "otro")
    assert paths.to_stored(inside, base) == "@app/Descargas/Pelis"
    assert paths.to_stored(base, base) == "@app"
    assert paths.to_stored(outside, base) == outside
    assert paths.from_stored("@app/Descargas/Pelis", base) == os.path.normpath(inside)
    assert paths.from_stored("@app", base) == os.path.normpath(base)
    assert paths.from_stored(outside, base) == outside
    # La app se movió a otra carpeta/unidad: la ruta se resuelve contra la nueva base.
    moved = str(tmp_path / "F" / "szewqTorrent")
    assert paths.from_stored("@app/Descargas", moved) == os.path.join(moved, "Descargas")


def test_data_dir_is_next_to_app():
    if os.environ.get("SZEWQ_DATA_DIR"):
        return
    assert paths.data_dir() == os.path.join(paths.app_dir(), paths.DATA_DIRNAME)
    assert paths.is_portable()
    assert paths.default_download_dir() == os.path.join(paths.app_dir(), "Descargas")


def test_settings_store_relative(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path / "app"))
    monkeypatch.setattr(paths, "is_portable", lambda: True)
    p = str(tmp_path / "s.json")
    s = Settings(download_dir=str(tmp_path / "app" / "Descargas"))
    s.save(p)
    assert '"@app/Descargas"' in open(p, encoding="utf-8").read()
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path / "movida"))
    assert Settings.load(p).download_dir == str(tmp_path / "movida" / "Descargas")


def test_engine_resume_follows_moved_app(app, tmp_path):
    """Se descarga dentro de la app, se 'mueve el USB' y el torrent sigue completo."""
    src = str(tmp_path / "src")
    tpath = make_torrent(src, "carga", 1024 * 1024)
    base1 = str(tmp_path / "E" / "szewqTorrent")
    dl1 = os.path.join(base1, "Descargas")

    def eng(base, dl):
        return Engine(Settings(download_dir=dl, listen_port=1), data_dir=os.path.join(base, "szewqTorrent_data"),
                      listen_interfaces="127.0.0.1:0", local_only=True, portable_base=base)

    seeder = Engine(Settings(download_dir=src, listen_port=1), data_dir=str(tmp_path / "seed"),
                    listen_interfaces="127.0.0.1:0", local_only=True)
    seeder.start()
    seeder.add_torrent_file(tpath)
    assert pump(app, lambda: seeder.views and all(v.seeding for v in seeder.views.values()), 20)

    e1 = eng(base1, dl1)
    e1.start()
    tid = e1.add_torrent_file(tpath)
    assert pump(app, lambda: tid in e1.handles, 10)
    e1.handles[tid].connect_peer(("127.0.0.1", seeder.session.listen_port()))
    assert pump(app, lambda: tid in e1.views and e1.views[tid].finished, 30)
    e1.shutdown()
    seeder.shutdown()
    resume = os.path.join(base1, "szewqTorrent_data", "resume", tid + ".fastresume")
    import libtorrent as lt
    with open(resume, "rb") as f:
        assert lt.read_resume_data(f.read()).save_path == "@app/Descargas"

    base2 = str(tmp_path / "F" / "szewqTorrent")
    os.makedirs(os.path.dirname(base2))
    os.rename(base1, base2)
    e2 = eng(base2, os.path.join(base2, "Descargas"))
    e2.start()
    assert pump(app, lambda: tid in e2.views and e2.views[tid].finished, 20)
    assert e2.views[tid].save_path == os.path.join(base2, "Descargas")
    assert e2.views[tid].progress == 1.0
    e2.shutdown()
