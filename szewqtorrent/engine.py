"""Motor BitTorrent: envoltorio de libtorrent orientado a eventos Qt.

Toda la interacción con libtorrent ocurre en el hilo principal mediante
temporizadores (las llamadas a libtorrent no bloquean: el trabajo pesado
lo hacen los hilos internos de libtorrent), así que no hay condiciones
de carrera con la interfaz.
"""
from __future__ import annotations

import glob
import logging
import os
import random
import time

import libtorrent as lt
from PySide6.QtCore import QObject, QTimer, Signal

from .settings import Settings
from .i18n import N_, tr
from .paths import from_stored, to_stored
from .utils import atomic_write, config_dir

log = logging.getLogger(__name__)

PUBLIC_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://tracker.torrent.eu.org:451/announce",
    "udp://exodus.desync.com:6969/announce",
    "udp://open.demonii.com:1337/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://explodie.org:6969/announce",
    "udp://tracker.dler.org:6969/announce",
    "udp://opentracker.io:6969/announce",
    "udp://tracker.tiny-vps.com:6969/announce",
    "udp://tracker.theoks.net:6969/announce",
    "https://tracker.tamersunion.org:443/announce",
]

DHT_BOOTSTRAP = ",".join(
    [
        "dht.libtorrent.org:25401",
        "router.bittorrent.com:6881",
        "router.utorrent.com:6881",
        "dht.transmissionbt.com:6881",
        "dht.aelitis.com:6881",
    ]
)

# Prioridades de archivo
PRIO_SKIP = 0
PRIO_NORMAL = 4
PRIO_HIGH = 7

_TS = lt.torrent_status


def file_layout(ti):
    """file_storage del torrent (API nueva de libtorrent 2.1 con respaldo a la antigua)."""
    return ti.layout() if hasattr(ti, "layout") else ti.files()


def torrent_id(handle_or_hashes) -> str:
    """Identificador estable (hex del mejor info-hash)."""
    hashes = handle_or_hashes
    if isinstance(handle_or_hashes, lt.torrent_handle):
        hashes = handle_or_hashes.info_hashes()
    return str(hashes.get_best())


class TorrentView:
    """Instantánea inmutable y barata de un torrent para la interfaz."""

    __slots__ = (
        "id", "handle", "name", "size", "done", "progress", "state", "status_text",
        "category", "down_rate", "up_rate", "eta", "seeds", "peers", "seeds_total",
        "peers_total", "ratio", "uploaded", "downloaded", "save_path", "added",
        "queue", "error", "paused", "finished", "seeding", "has_metadata",
        "sequential", "num_pieces", "availability", "completed_time",
        "connections",
    )

    @staticmethod
    def from_status(st) -> "TorrentView":
        v = TorrentView()
        v.handle = st.handle
        v.id = torrent_id(st.info_hashes)
        v.has_metadata = st.has_metadata
        v.name = st.name or v.id
        v.size = st.total_wanted
        v.done = st.total_wanted_done
        v.progress = st.progress
        v.state = st.state
        v.down_rate = st.download_payload_rate
        v.up_rate = st.upload_payload_rate
        v.seeds = st.num_seeds
        v.peers = st.num_peers - st.num_seeds
        v.seeds_total = max(st.num_complete, st.list_seeds, 0)
        v.peers_total = max(st.num_incomplete, st.list_peers - st.list_seeds, 0)
        v.uploaded = st.all_time_upload
        v.downloaded = st.all_time_download
        v.connections = st.num_connections
        base = st.all_time_download if st.all_time_download > 0 else st.total_wanted_done
        if base > 0:
            v.ratio = st.all_time_upload / base
        else:
            v.ratio = float("inf") if st.all_time_upload > 0 else 0.0
        v.save_path = st.save_path
        v.added = st.added_time
        v.completed_time = st.completed_time
        v.queue = st.queue_position
        v.num_pieces = st.num_pieces
        v.availability = st.distributed_copies
        err = st.errc
        v.error = err.message() if err and err.value() != 0 else ""
        auto = bool(st.flags & lt.torrent_flags.auto_managed)
        paused = bool(st.flags & lt.torrent_flags.paused)
        v.sequential = bool(st.flags & lt.torrent_flags.sequential_download)
        v.finished = st.is_finished
        v.seeding = st.is_seeding
        v.paused = paused and not auto
        # libtorrent promedia las tasas y tarda en llevarlas a 0: corregimos estados sin tráfico.
        if paused:
            v.down_rate = v.up_rate = 0
        elif v.finished:
            v.down_rate = 0
        remaining = max(0, st.total_wanted - st.total_wanted_done)
        if not v.has_metadata:
            v.eta = None
        elif v.finished or remaining == 0:
            v.eta = 0
        elif v.down_rate > 0:
            v.eta = remaining / v.down_rate
        else:
            v.eta = None

        S = _TS.states
        if v.error:
            v.status_text, v.category = N_("Error"), "error"
        elif st.moving_storage:
            v.status_text, v.category = N_("Moviendo"), "downloading"
        elif paused and not auto:
            if v.finished:
                v.status_text, v.category = N_("Completado"), "paused"
            else:
                v.status_text, v.category = N_("Pausado"), "paused"
        elif paused and auto:
            v.status_text, v.category = (N_("En cola (subida)") if v.finished else N_("En cola")), (
                "seeding" if v.finished else "downloading"
            )
        elif v.state in (S.checking_files, S.queued_for_checking, S.checking_resume_data):
            v.status_text, v.category = N_("Verificando"), "downloading"
        elif v.state == S.downloading_metadata:
            v.status_text, v.category = N_("Obteniendo metadatos"), "downloading"
        elif v.state == S.downloading:
            v.status_text = N_("Descargando") if v.down_rate > 0 else N_("Buscando pares")
            v.category = "downloading"
        elif v.state == S.seeding:
            v.status_text, v.category = N_("Compartiendo"), "seeding"
        elif v.state == S.finished:
            v.status_text, v.category = N_("Completado"), "seeding"
        elif v.state == S.allocating:
            v.status_text, v.category = N_("Reservando espacio"), "downloading"
        else:
            v.status_text, v.category = N_("Desconocido"), "downloading"
        return v

    @property
    def active(self) -> bool:
        return self.down_rate > 0 or self.up_rate > 0


class Engine(QObject):
    torrent_added = Signal(object)            # TorrentView
    torrents_updated = Signal(list)           # list[TorrentView] (solo los que cambiaron)
    torrent_removed = Signal(str)             # id
    torrent_finished = Signal(str, str)       # id, nombre
    session_stats = Signal(dict)              # métricas globales
    message = Signal(str, str)                # nivel ("info"/"warning"/"error"), texto

    def __init__(self, settings: Settings, data_dir: str | None = None, parent=None,
                 listen_interfaces: str | None = None, local_only: bool = False,
                 portable_base: str | None = None):
        super().__init__(parent)
        self.settings = settings
        self.data_dir = data_dir or config_dir()
        self.resume_dir = os.path.join(self.data_dir, "resume")
        os.makedirs(self.resume_dir, exist_ok=True)
        self._local_only = local_only
        # Base para rutas relativas en modo portable (None = rutas absolutas).
        if portable_base is not None:
            self._portable_base = portable_base
        else:
            from .paths import app_dir, is_portable
            self._portable_base = app_dir() if (data_dir is None and is_portable()) else None
        self._listen_override = listen_interfaces

        self.handles: dict[str, lt.torrent_handle] = {}
        self.views: dict[str, TorrentView] = {}
        self._pending_add: dict[str, dict] = {}
        # Torrents terminados cuyo aviso espera a que los datos estén escritos en disco.
        self._finish_pending: dict[str, str] = {}
        self._outstanding_resume = 0
        self._shutting_down = False
        self._metric_idx = {}
        self._last_stats_time = 0.0

        if self.settings.listen_port == 0:
            self.settings.listen_port = random.randint(20000, 60000)
            try:
                self.settings.save()
            except OSError:
                pass

        params = self._load_session_params()
        params.settings = self._build_settings()
        self.session = lt.session(params)

        for name in ("dht.dht_nodes", "net.recv_payload_bytes", "net.sent_payload_bytes",
                     "peer.num_peers_connected"):
            try:
                self._metric_idx[name] = lt.find_metric_idx(name)
            except Exception:  # pragma: no cover - métrica no disponible
                self._metric_idx[name] = -1

        self._alert_timer = QTimer(self)
        self._alert_timer.setInterval(200)
        self._alert_timer.timeout.connect(self._process_alerts)

        self._update_timer = QTimer(self)
        self._update_timer.setInterval(1000)
        self._update_timer.timeout.connect(self._request_updates)

        self._save_timer = QTimer(self)
        self._save_timer.setInterval(120_000)
        self._save_timer.timeout.connect(self.save_all_resume)

    # ------------------------------------------------------------------ setup
    def start(self) -> None:
        self._load_resume_files()
        self._alert_timer.start()
        self._update_timer.start()
        self._save_timer.start()

    def _session_state_path(self) -> str:
        return os.path.join(self.data_dir, "session.state")

    def _load_session_params(self) -> lt.session_params:
        path = self._session_state_path()
        if not self._local_only and os.path.isfile(path):
            try:
                with open(path, "rb") as f:
                    # Solo cargamos el estado DHT; los ajustes los aplicamos siempre nosotros.
                    return lt.read_session_params(f.read(), lt.save_state_flags_t.save_dht_state)
            except Exception as e:
                log.warning("No se pudo leer el estado de la sesión: %s", e)
        return lt.session_params()

    def _build_settings(self) -> dict:
        s = self.settings
        cpu = os.cpu_count() or 4
        port = s.listen_port
        listen = self._listen_override or f"0.0.0.0:{port},[::]:{port}"
        mask = (
            lt.alert.category_t.error_notification
            | lt.alert.category_t.status_notification
            | lt.alert.category_t.storage_notification
            | lt.alert.category_t.stats_notification
        )
        enc = s.encryption if s.encryption in (0, 1, 2) else 1
        pack = {
            "listen_interfaces": listen,
            "alert_mask": int(mask),
            "alert_queue_size": 10000,
            # --- Conexiones: muchas y rápido ---
            "connections_limit": max(50, s.max_connections),
            "connection_speed": 200,
            "torrent_connect_boost": 100,
            "peer_connect_timeout": 7,
            "max_peerlist_size": 4000,
            "max_paused_peerlist_size": 1000,
            "unchoke_slots_limit": s.max_uploads if s.max_uploads > 0 else -1,
            "mixed_mode_algorithm": 0,  # prefer_tcp
            "enable_incoming_utp": True,
            "enable_outgoing_utp": True,
            "enable_incoming_tcp": True,
            "enable_outgoing_tcp": True,
            # --- Pipeline de peticiones ---
            "request_queue_time": 3,
            "max_out_request_queue": 1500,
            "max_allowed_in_request_queue": 2000,
            "strict_end_game_mode": False,
            "whole_pieces_threshold": 20,
            # --- Disco ---
            "aio_threads": min(16, max(4, cpu)),
            "hashing_threads": min(8, max(2, cpu // 2)),
            "file_pool_size": 200,
            "max_queued_disk_bytes": 64 * 1024 * 1024,
            "send_buffer_watermark": 4 * 1024 * 1024,
            "send_buffer_low_watermark": 512 * 1024,
            "send_buffer_watermark_factor": 150,
            # --- Trackers / descubrimiento ---
            "announce_to_all_trackers": True,
            "announce_to_all_tiers": True,
            "enable_dht": s.enable_dht and not self._local_only,
            "enable_lsd": s.enable_lsd and not self._local_only,
            "enable_upnp": s.enable_upnp and not self._local_only,
            "enable_natpmp": s.enable_natpmp and not self._local_only,
            "dht_bootstrap_nodes": DHT_BOOTSTRAP,
            # --- Cola ---
            "active_downloads": s.active_downloads if s.active_downloads > 0 else -1,
            "active_seeds": s.active_seeds if s.active_seeds > 0 else -1,
            "active_limit": 1000,
            "active_checking": 2,
            "dont_count_slow_torrents": True,
            "auto_manage_startup": 30,
            # --- Límites de velocidad (0 = ilimitado) ---
            "download_rate_limit": s.download_limit_kib * 1024,
            "upload_rate_limit": s.upload_limit_kib * 1024,
            # --- Cifrado ---
            "out_enc_policy": enc,
            "in_enc_policy": enc,
            "allowed_enc_level": 3,
            "prefer_rc4": False,
        }
        if self._local_only:
            pack["allow_multiple_connections_per_ip"] = True
            pack["enable_ip_notifier"] = False
        return pack

    def apply_settings(self) -> None:
        self.session.apply_settings(self._build_settings())
        for h in self.handles.values():
            if h.is_valid():
                h.set_max_connections(self.settings.max_connections_per_torrent or -1)

    # ------------------------------------------------------------ añadir
    def _prepare_atp(self, atp: lt.add_torrent_params, save_path: str | None,
                     paused: bool | None, sequential: bool = False,
                     file_priorities: list[int] | None = None) -> lt.add_torrent_params:
        atp.save_path = save_path or self.settings.download_dir
        os.makedirs(atp.save_path, exist_ok=True)
        flags = atp.flags | lt.torrent_flags.auto_managed | lt.torrent_flags.update_subscribe
        flags &= ~lt.torrent_flags.duplicate_is_error
        if paused is None:
            paused = self.settings.start_paused
        if paused:
            flags |= lt.torrent_flags.paused
            flags &= ~lt.torrent_flags.auto_managed
        else:
            flags &= ~lt.torrent_flags.paused
        if sequential:
            flags |= lt.torrent_flags.sequential_download
        atp.flags = flags
        atp.storage_mode = (
            lt.storage_mode_t.storage_mode_allocate if self.settings.preallocate
            else lt.storage_mode_t.storage_mode_sparse
        )
        atp.max_connections = self.settings.max_connections_per_torrent or -1
        if file_priorities is not None:
            atp.file_priorities = list(file_priorities)
        is_private = atp.ti is not None and atp.ti.priv()
        if self.settings.add_public_trackers and not is_private and not self._local_only:
            existing = set(atp.trackers)
            atp.trackers = list(atp.trackers) + [t for t in PUBLIC_TRACKERS if t not in existing]
        return atp

    def add_torrent_file(self, path: str, save_path: str | None = None,
                         paused: bool | None = None, sequential: bool = False,
                         file_priorities: list[int] | None = None) -> str | None:
        """Añade un archivo .torrent. Devuelve el id o None si falla."""
        try:
            ti = lt.torrent_info(path)
        except Exception as e:
            self.message.emit("error", tr("No se pudo leer el torrent:\n{path}\n\n{error}", path=path, error=e))
            return None
        return self.add_torrent_info(ti, save_path, paused, sequential, file_priorities)

    def add_torrent_info(self, ti: lt.torrent_info, save_path: str | None = None,
                         paused: bool | None = None, sequential: bool = False,
                         file_priorities: list[int] | None = None) -> str | None:
        tid = torrent_id(ti.info_hashes())
        if tid in self.handles or tid in self._pending_add:
            self._merge_trackers(tid, [t.url for t in ti.trackers()])
            self.message.emit("info", tr("«{name}» ya está en la lista.", name=ti.name()))
            return tid
        atp = lt.add_torrent_params()
        atp.ti = ti
        try:
            atp = self._prepare_atp(atp, save_path, paused, sequential, file_priorities)
        except OSError as e:
            self.message.emit("error", tr("No se puede usar la carpeta de destino:\n{error}", error=e))
            return None
        self._pending_add[tid] = {}
        self.session.async_add_torrent(atp)
        return tid

    def add_magnet(self, uri: str, save_path: str | None = None,
                   paused: bool | None = None, sequential: bool = False) -> str | None:
        try:
            atp = lt.parse_magnet_uri(uri)
        except Exception as e:
            self.message.emit("error", tr("Enlace magnet no válido:\n{error}", error=e))
            return None
        tid = torrent_id(atp.info_hashes)
        if tid in self.handles or tid in self._pending_add:
            self._merge_trackers(tid, list(atp.trackers))
            self.message.emit("info", tr("Ese magnet ya está en la lista."))
            return tid
        try:
            atp = self._prepare_atp(atp, save_path, paused, sequential)
        except OSError as e:
            self.message.emit("error", tr("No se puede usar la carpeta de destino:\n{error}", error=e))
            return None
        self._pending_add[tid] = {}
        self.session.async_add_torrent(atp)
        return tid

    def _merge_trackers(self, tid: str, urls: list[str]) -> None:
        h = self.handles.get(tid)
        if not h or not h.is_valid():
            return
        current = {self._tracker_url(t) for t in h.trackers()}
        for i, url in enumerate(urls):
            if url and url not in current:
                h.add_tracker({"url": url, "tier": i})

    @staticmethod
    def _tracker_url(t) -> str:
        return t["url"] if isinstance(t, dict) else t.url

    def _load_resume_files(self) -> None:
        for path in sorted(glob.glob(os.path.join(self.resume_dir, "*.fastresume"))):
            try:
                with open(path, "rb") as f:
                    atp = lt.read_resume_data(f.read())
            except Exception as e:
                log.warning("Resume corrupto %s: %s", path, e)
                try:
                    os.replace(path, path + ".bad")
                except OSError:
                    pass
                continue
            tid = torrent_id(atp.info_hashes)
            if tid in self._pending_add:
                continue
            atp.save_path = from_stored(atp.save_path, self._portable_base)
            atp.flags &= ~lt.torrent_flags.duplicate_is_error
            atp.flags |= lt.torrent_flags.update_subscribe
            self._pending_add[tid] = {"resumed": True}
            self.session.async_add_torrent(atp)

    # ---------------------------------------------------------- acciones
    def _h(self, tid: str) -> lt.torrent_handle | None:
        h = self.handles.get(tid)
        return h if h is not None and h.is_valid() else None

    def pause(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.unset_flags(lt.torrent_flags.auto_managed)
            h.pause(lt.torrent_handle.graceful_pause)
            h.save_resume_data(lt.torrent_handle.save_info_dict)
            self._outstanding_resume += 1

    def resume(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.set_flags(lt.torrent_flags.auto_managed)
            h.resume()

    def force_start(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.unset_flags(lt.torrent_flags.auto_managed)
            h.resume()

    def pause_all(self) -> None:
        for tid in list(self.handles):
            self.pause(tid)

    def resume_all(self) -> None:
        for tid in list(self.handles):
            self.resume(tid)

    def recheck(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.force_recheck()

    def reannounce(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.force_reannounce(0, -1)
            if self.settings.enable_dht:
                h.force_dht_announce()

    def set_sequential(self, tid: str, on: bool) -> None:
        h = self._h(tid)
        if h:
            if on:
                h.set_flags(lt.torrent_flags.sequential_download)
            else:
                h.unset_flags(lt.torrent_flags.sequential_download)

    def set_torrent_limits(self, tid: str, down_kib: int, up_kib: int) -> None:
        h = self._h(tid)
        if h:
            h.set_download_limit(down_kib * 1024 if down_kib > 0 else -1)
            h.set_upload_limit(up_kib * 1024 if up_kib > 0 else -1)

    def torrent_limits(self, tid: str) -> tuple[int, int]:
        h = self._h(tid)
        if not h:
            return 0, 0
        d, u = h.download_limit(), h.upload_limit()
        return (d // 1024 if d > 0 else 0), (u // 1024 if u > 0 else 0)

    def queue_up(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.queue_position_up()

    def queue_down(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.queue_position_down()

    def queue_top(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.queue_position_top()

    def queue_bottom(self, tid: str) -> None:
        h = self._h(tid)
        if h:
            h.queue_position_bottom()

    def move_storage(self, tid: str, new_path: str) -> None:
        h = self._h(tid)
        if h:
            try:
                os.makedirs(new_path, exist_ok=True)
            except OSError as e:
                self.message.emit("error", tr("No se puede usar esa carpeta:\n{error}", error=e))
                return
            h.move_storage(new_path, lt.move_flags_t.dont_replace)

    def magnet_uri(self, tid: str) -> str:
        h = self._h(tid)
        return lt.make_magnet_uri(h) if h else ""

    def remove(self, tid: str, delete_files: bool = False) -> None:
        h = self._h(tid)
        if h:
            self.session.remove_torrent(h, lt.session.delete_files if delete_files else 0)
        self._forget(tid)

    def _forget(self, tid: str) -> None:
        self.handles.pop(tid, None)
        self.views.pop(tid, None)
        self._finish_pending.pop(tid, None)
        try:
            os.remove(os.path.join(self.resume_dir, tid + ".fastresume"))
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning("No se pudo borrar resume de %s: %s", tid, e)
        self.torrent_removed.emit(tid)

    # ------------------------------------------- información de detalle
    def files(self, tid: str) -> list[dict]:
        h = self._h(tid)
        if not h:
            return []
        ti = h.torrent_file()
        if ti is None:
            return []
        fs = file_layout(ti)
        progress = h.file_progress(lt.torrent_handle.piece_granularity)
        prios = h.get_file_priorities()
        out = []
        for i in range(fs.num_files()):
            size = fs.file_size(i)
            done = progress[i] if i < len(progress) else 0
            out.append({
                "index": i,
                "path": fs.file_path(i),
                "size": size,
                "done": done,
                "progress": (done / size) if size else 1.0,
                "priority": prios[i] if i < len(prios) else PRIO_NORMAL,
                "pad": bool(fs.file_flags(i) & lt.file_storage.flag_pad_file),
            })
        return out

    def set_file_priority(self, tid: str, index: int, prio: int) -> None:
        h = self._h(tid)
        if h:
            h.file_priority(index, prio)

    def peers(self, tid: str) -> list:
        h = self._h(tid)
        return h.get_peer_info() if h else []

    def trackers(self, tid: str) -> list[dict]:
        h = self._h(tid)
        if not h:
            return []
        out = []
        for t in h.trackers():
            if isinstance(t, dict):
                url, tier = t.get("url", ""), t.get("tier", 0)
                eps = t.get("endpoints", [])
            else:
                url, tier = t.url, t.tier
                eps = getattr(t, "endpoints", [])
            status, peers, seeds, msg = N_("No contactado"), -1, -1, ""
            for ep in eps:
                hashes = ep.get("info_hashes", []) if isinstance(ep, dict) else getattr(ep, "info_hashes", [])
                for ih in hashes:
                    g = (lambda k, d=None: ih.get(k, d)) if isinstance(ih, dict) else (
                        lambda k, d=None: getattr(ih, k, d))
                    seeds = max(seeds, g("scrape_complete", -1) or -1)
                    peers = max(peers, g("scrape_incomplete", -1) or -1)
                    if g("updating", False):
                        status = N_("Actualizando")
                    elif g("fails", 0):
                        status = N_("Error")
                        m = g("message", "") or ""
                        le = g("last_error")
                        if le is not None and hasattr(le, "message") and le.value():
                            m = m or le.message()
                        msg = m
                    elif g("start_sent", False):
                        status = N_("Funcionando")
                    if status == N_("Funcionando"):
                        break
            out.append({"url": url, "tier": tier, "status": status, "seeds": seeds,
                        "peers": peers, "message": msg})
        return out

    def add_trackers(self, tid: str, urls: list[str]) -> None:
        self._merge_trackers(tid, urls)

    def torrent_info(self, tid: str):
        h = self._h(tid)
        return h.torrent_file() if h else None

    # ------------------------------------------------------- alertas
    def _request_updates(self) -> None:
        self.session.post_torrent_updates()
        self.session.post_session_stats()
        self.session.post_dht_stats()

    def _process_alerts(self) -> None:
        alerts = self.session.pop_alerts()
        if not alerts:
            return
        updated: dict[str, TorrentView] = {}
        for a in alerts:
            try:
                self._handle_alert(a, updated)
            except Exception:  # nunca dejar que una alerta rara tumbe la app
                log.exception("Error procesando alerta %s", type(a).__name__)
        if updated:
            self.torrents_updated.emit(list(updated.values()))

    def _handle_alert(self, a, updated: dict) -> None:
        if isinstance(a, lt.state_update_alert):
            for st in a.status:
                tid = torrent_id(st.info_hashes)
                if tid not in self.handles:
                    continue
                v = TorrentView.from_status(st)
                self.views[tid] = v
                updated[tid] = v
                self._check_ratio(v)

        elif isinstance(a, lt.add_torrent_alert):
            h = a.handle
            atp_hashes = a.params.info_hashes
            if a.params.ti is not None:
                atp_hashes = a.params.ti.info_hashes()
            pending_tid = torrent_id(atp_hashes)
            info = self._pending_add.pop(pending_tid, {})
            if a.error.value():
                log.warning("Fallo al añadir torrent: %s", a.error.message())
                self.message.emit("error", tr("No se pudo añadir el torrent: {error}", error=a.error.message()))
                return
            tid = torrent_id(h)
            self._pending_add.pop(tid, None)
            self.handles[tid] = h
            st = h.status()
            v = TorrentView.from_status(st)
            self.views[tid] = v
            log.info("Torrent añadido: %s (%s)", v.name, tid)
            self.torrent_added.emit(v)
            if not info.get("resumed"):
                # Guardar enseguida para que sobreviva a un cierre inesperado.
                h.save_resume_data(lt.torrent_handle.save_info_dict)
                self._outstanding_resume += 1

        elif isinstance(a, lt.torrent_finished_alert):
            tid = torrent_id(a.handle)
            # Solo notificar si realmente se descargó algo en esta sesión
            # (evita avisos al reabrir torrents ya completos o al verificar datos existentes).
            if a.handle.is_valid() and tid in self.handles:
                st = a.handle.status()
                if st.total_payload_download > 0:
                    # libtorrent marca el torrent como terminado cuando las piezas están verificadas,
                    # pero puede tener datos aún en memoria: avisamos tras volcarlos al disco.
                    self._finish_pending[tid] = st.name or tid
            if a.handle.is_valid():
                a.handle.save_resume_data(lt.torrent_handle.save_info_dict
                                          | lt.torrent_handle.flush_disk_cache)
                self._outstanding_resume += 1

        elif isinstance(a, lt.metadata_received_alert):
            h = a.handle
            tid = torrent_id(h)
            if h.is_valid():
                ti = h.torrent_file()
                if ti is not None and ti.priv():
                    # Torrent privado: quitar trackers públicos añadidos.
                    keep = [t for t in h.trackers() if self._tracker_url(t) not in PUBLIC_TRACKERS]
                    h.replace_trackers(keep)
                h.save_resume_data(lt.torrent_handle.save_info_dict)
                self._outstanding_resume += 1
            self.message.emit("metadata", tid)

        elif isinstance(a, lt.save_resume_data_alert):
            self._outstanding_resume = max(0, self._outstanding_resume - 1)
            try:
                tid = torrent_id(a.handle) if a.handle.is_valid() else torrent_id(a.params.info_hashes)
            except Exception:
                tid = torrent_id(a.params.info_hashes)
            if tid not in self.handles:
                return  # eliminado mientras se guardaba
            self._emit_finished(tid)
            params = a.params
            # Portable: guardar la carpeta relativa a la app si está dentro de ella.
            if self._portable_base:
                params.save_path = to_stored(params.save_path, self._portable_base)
            data = lt.write_resume_data_buf(params)
            try:
                atomic_write(os.path.join(self.resume_dir, tid + ".fastresume"), data)
            except OSError as e:
                log.warning("No se pudo guardar resume: %s", e)

        elif isinstance(a, lt.save_resume_data_failed_alert):
            self._outstanding_resume = max(0, self._outstanding_resume - 1)
            try:
                self._emit_finished(torrent_id(a.handle))
            except Exception:
                pass

        elif isinstance(a, lt.session_stats_alert):
            self._handle_stats(a)

        elif isinstance(a, lt.file_error_alert):
            self.message.emit("error", tr("Error de disco en «{name}»:\n{error}\n{file}", name=a.torrent_name,
                                 error=a.error.message(), file=a.filename()))

        elif isinstance(a, lt.listen_failed_alert):
            self.message.emit("warning", tr("No se pudo abrir el puerto de escucha: {error}", error=a.message()))

        elif isinstance(a, lt.torrent_error_alert):
            self.message.emit("error", a.message())

        elif isinstance(a, lt.storage_moved_failed_alert):
            self.message.emit("error", tr("No se pudo mover: {error}", error=a.message()))

    def _emit_finished(self, tid: str) -> None:
        name = self._finish_pending.pop(tid, None)
        if name is None:
            return
        self.torrent_finished.emit(tid, name)
        if not self.settings.seed_after_download:
            self.pause(tid)

    def _check_ratio(self, v: TorrentView) -> None:
        limit = self.settings.ratio_limit
        if limit > 0 and v.seeding and not v.paused and v.ratio != float("inf") and v.ratio >= limit:
            self.pause(v.id)

    def _handle_stats(self, a) -> None:
        values = a.values
        if isinstance(values, dict):
            get = (lambda name: values.get(name, 0))
        else:  # versiones antiguas: lista indexada por métrica
            get = (lambda name: values[self._metric_idx.get(name, -1)]
                   if 0 <= self._metric_idx.get(name, -1) < len(values) else 0)
        down = up = 0
        for v in self.views.values():
            down += v.down_rate
            up += v.up_rate
        stats = {
            "dht_nodes": get("dht.dht_nodes"),
            "peers": get("peer.num_peers_connected"),
            "down_rate": down,
            "up_rate": up,
            "port": self.session.listen_port() if self.session.is_listening() else 0,
        }
        self.session_stats.emit(stats)

    # ------------------------------------------------------- guardado
    def save_all_resume(self, force: bool = False) -> int:
        n = 0
        for h in list(self.handles.values()):
            if not h.is_valid():
                continue
            if force or h.need_save_resume_data():
                flags = lt.torrent_handle.save_info_dict
                if force:
                    flags |= lt.torrent_handle.flush_disk_cache
                h.save_resume_data(flags)
                n += 1
        self._outstanding_resume += n
        return n

    def shutdown(self, timeout: float = 10.0) -> None:
        """Guarda todo y cierra la sesión limpiamente."""
        if self._shutting_down:
            return
        self._shutting_down = True
        for t in (self._alert_timer, self._update_timer, self._save_timer):
            t.stop()
        self.session.pause()
        # Procesar alertas pendientes antes de pedir el guardado final.
        for a in self.session.pop_alerts():
            try:
                self._handle_alert(a, {})
            except Exception:
                log.exception("alerta en cierre")
        self._outstanding_resume = 0
        self.save_all_resume(force=True)
        deadline = time.monotonic() + timeout
        while self._outstanding_resume > 0 and time.monotonic() < deadline:
            self.session.wait_for_alert(250)
            for a in self.session.pop_alerts():
                if isinstance(a, (lt.save_resume_data_alert, lt.save_resume_data_failed_alert)):
                    try:
                        self._handle_alert(a, {})
                    except Exception:
                        log.exception("resume en cierre")
        if not self._local_only:
            try:
                state = lt.write_session_params_buf(
                    self.session.session_state(lt.save_state_flags_t.save_dht_state),
                    lt.save_state_flags_t.save_dht_state,
                )
                atomic_write(self._session_state_path(), state)
            except Exception as e:
                log.warning("No se pudo guardar el estado DHT: %s", e)
