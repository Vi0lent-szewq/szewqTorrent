"""Prueba de extremo a extremo: un motor comparte, otro descarga por localhost."""
import os
import time

import libtorrent as lt

from szewqtorrent.engine import Engine
from szewqtorrent.settings import Settings


def sha256(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def make_torrent(src_dir, name, size):
    os.makedirs(os.path.join(src_dir, name), exist_ok=True)
    with open(os.path.join(src_dir, name, "a.bin"), "wb") as f:
        f.write(os.urandom(size))
    with open(os.path.join(src_dir, name, "b.txt"), "wb") as f:
        f.write(b"hola szewqTorrent\n" * 1000)
    files = lt.list_files(os.path.join(src_dir, name))
    ct = lt.create_torrent(files, 256 * 1024)
    lt.set_piece_hashes(ct, src_dir)
    data = lt.bencode(ct.generate())
    path = os.path.join(src_dir, name + ".torrent")
    with open(path, "wb") as f:
        f.write(data)
    return path


def pump(app, cond, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def mk_engine(tmp, sub, dl_dir):
    s = Settings(download_dir=dl_dir, listen_port=1, add_public_trackers=True)
    e = Engine(s, data_dir=os.path.join(tmp, sub), listen_interfaces="127.0.0.1:0", local_only=True)
    return e


def test_seed_download_resume(app, tmp_path):
    tmp = str(tmp_path)
    src = os.path.join(tmp, "src")
    tpath = make_torrent(src, "payload", 6 * 1024 * 1024 + 123)

    seeder = mk_engine(tmp, "seed_cfg", src)
    seeder.start()
    sid = seeder.add_torrent_file(tpath)
    assert pump(app, lambda: sid in seeder.views and seeder.views[sid].seeding, 20), "seeder no llegó a seed"

    dl_dir = os.path.join(tmp, "dl")
    leech = mk_engine(tmp, "leech_cfg", dl_dir)
    finished = []
    leech.torrent_finished.connect(lambda tid, name: finished.append((tid, name)))
    leech.start()
    lid = leech.add_torrent_file(tpath)
    assert lid == sid
    assert pump(app, lambda: lid in leech.handles, 10)
    port = seeder.session.listen_port()
    leech.handles[lid].connect_peer(("127.0.0.1", port))
    assert pump(app, lambda: lid in leech.views and leech.views[lid].finished, 60), "no terminó la descarga"
    assert pump(app, lambda: finished, 5)
    assert finished[0] == (lid, "payload")
    # El aviso de "terminado" llega cuando los datos ya están en disco: el archivo debe ser idéntico.
    for name in ("a.bin", "b.txt"):
        assert sha256(os.path.join(src, "payload", name)) == sha256(os.path.join(dl_dir, "payload", name))

    files = leech.files(lid)
    assert len([f for f in files if not f["pad"]]) == 2
    assert all(f["progress"] == 1.0 for f in files)
    assert leech.trackers(lid) == []  # local_only => sin trackers públicos
    assert leech.magnet_uri(lid).startswith("magnet:?")

    leech.shutdown()
    assert os.path.isfile(os.path.join(tmp, "leech_cfg", "resume", lid + ".fastresume"))
    leech = None  # liberar la sesión antes de reabrir

    # Reabrir: el torrent debe restaurarse completo, sin volver a descargar.
    leech2 = mk_engine(tmp, "leech_cfg", dl_dir)
    finished2 = []
    leech2.torrent_finished.connect(lambda tid, name: finished2.append(tid))
    leech2.start()
    assert pump(app, lambda: lid in leech2.views and leech2.views[lid].finished, 20), "no se restauró"
    assert leech2.views[lid].progress == 1.0
    pump(app, lambda: False, 1.5)
    assert finished2 == []  # no repetir el aviso de "completado" al reabrir

    # Pausar / reanudar / eliminar
    leech2.pause(lid)
    assert pump(app, lambda: leech2.views[lid].paused, 10)
    leech2.resume(lid)
    assert pump(app, lambda: not leech2.views[lid].paused, 10)
    removed = []
    leech2.torrent_removed.connect(removed.append)
    leech2.remove(lid, delete_files=True)
    assert removed == [lid]
    assert not os.path.exists(os.path.join(tmp, "leech_cfg", "resume", lid + ".fastresume"))
    assert pump(app, lambda: not os.path.exists(os.path.join(dl_dir, "payload", "a.bin")), 10)
    leech2.shutdown()
    seeder.shutdown()


def test_magnet_and_duplicates(app, tmp_path):
    e = mk_engine(str(tmp_path), "cfg", str(tmp_path / "dl"))
    msgs = []
    e.message.connect(lambda lvl, t: msgs.append((lvl, t)))
    e.start()
    m = "magnet:?xt=urn:btih:" + "c" * 40 + "&dn=prueba"
    tid = e.add_magnet(m)
    assert tid == "c" * 40
    assert pump(app, lambda: tid in e.views, 10)
    assert e.views[tid].status_text in ("Obteniendo metadatos", "En cola", "Buscando pares")
    assert e.add_magnet(m) == tid
    assert any("ya está" in t for _, t in msgs)
    assert e.add_magnet("magnet:?garbage") is None
    assert e.add_torrent_file(str(tmp_path / "noexiste.torrent")) is None
    e.shutdown()


def test_session_stats_signal(app, tmp_path):
    e = mk_engine(str(tmp_path), "cfg", str(tmp_path / "dl"))
    got = []
    e.session_stats.connect(got.append)
    e.start()
    assert pump(app, lambda: got, 5)
    assert set(got[0]) >= {"dht_nodes", "peers", "down_rate", "up_rate", "port"}
    assert got[0]["port"] > 0
    e.shutdown()


def test_bad_save_path(app, tmp_path):
    e = mk_engine(str(tmp_path), "cfg", str(tmp_path / "dl"))
    msgs = []
    e.message.connect(lambda lvl, t: msgs.append((lvl, t)))
    e.start()
    blocker = tmp_path / "soy_un_archivo"
    blocker.write_text("x")
    tid = e.add_magnet("magnet:?xt=urn:btih:" + "7" * 40, save_path=str(blocker / "sub"))
    assert tid is None
    assert msgs and msgs[-1][0] == "error"
    e.shutdown()
