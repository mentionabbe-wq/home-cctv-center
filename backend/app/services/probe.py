"""Uji kompatibilitas kamera (wizard onboarding).

Urutan (berhenti sedini mungkin, dan TIDAK menebak password berulang kali
karena kamera seperti Tapo mengunci akun setelah beberapa login gagal):

  1. Port: RTSP (554/8554), ONVIF (2020/80/8000/8899), Tapo (443).
  2. ONVIF GetProfiles -> GetStreamUri: menemukan path main & sub stream.
  3. RTSP: verifikasi path dengan ffprobe (codec, resolusi, fps). Bila ONVIF
     tidak ada, coba path umum per merek — maksimal beberapa kali, dan
     langsung berhenti bila kamera menjawab 401 (username/password salah).
  4. Sumber non-RTSP (tapo:// / tuya://): stream sementara dibuat di go2rtc
     Frigate, diperiksa dengan ffprobe lewat restream RTSP internal, lalu dihapus.

Hasil yang disimpan & dikirim ke klien tidak pernah memuat kredensial.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable

from app.services.cameras import Credentials, build_sources, redact
from app.services.onvif import OnvifClient, OnvifError

log = logging.getLogger(__name__)

ONVIF_PORTS = (2020, 80, 8000, 8899)
RTSP_FALLBACK_PORTS = (554, 8554)
MAX_RTSP_GUESSES = 6

# Path RTSP umum per merek: (main, sub)
PATH_CANDIDATES: dict[str, list[tuple[str, str | None]]] = {
    "tplink": [("/stream1", "/stream2")],
    "bardi": [
        ("/onvif1", "/onvif2"),
        ("/live/ch00_0", "/live/ch00_1"),
        ("/11", "/12"),
    ],
    "other": [
        ("/stream1", "/stream2"),
        ("/onvif1", "/onvif2"),
        ("/Streaming/Channels/101", "/Streaming/Channels/102"),
        ("/cam/realmonitor?channel=1&subtype=0", "/cam/realmonitor?channel=1&subtype=1"),
        ("/live/ch00_0", "/live/ch00_1"),
        ("/h264Preview_01_main", "/h264Preview_01_sub"),
    ],
}


@dataclass
class StreamInfo:
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    audio_codec: str | None = None

    @property
    def resolution(self) -> str | None:
        return f"{self.width}x{self.height}" if self.width and self.height else None


@dataclass
class FfprobeResult:
    ok: bool
    info: StreamInfo | None = None
    error_kind: str | None = None  # auth | not_found | unreachable | timeout | unavailable | other
    message: str | None = None


@dataclass
class Step:
    key: str
    label: str
    ok: bool | None  # None = dilewati
    detail: str


@dataclass
class ProbeReport:
    success: bool
    summary: str
    steps: list[Step] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    discovered: dict[str, Any] = field(default_factory=dict)

    def to_result(self) -> dict[str, Any]:
        """Bentuk yang disimpan di DB & dikirim ke klien (tanpa rahasia)."""
        return {
            "success": self.success,
            "summary": self.summary,
            "steps": [asdict(s) for s in self.steps],
            "warnings": self.warnings,
            "streams": {
                "main": {
                    "path": self.discovered.get("main_path"),
                    "resolution": self.discovered.get("main_resolution"),
                    "codec": self.discovered.get("main_codec"),
                },
                "sub": {
                    "path": self.discovered.get("sub_path"),
                    "resolution": self.discovered.get("sub_resolution"),
                    "codec": self.discovered.get("sub_codec"),
                },
            },
        }


def _parse_fps(rate: str | None) -> float | None:
    if not rate or rate in ("0/0", "0"):
        return None
    try:
        num, _, den = rate.partition("/")
        value = float(num) / float(den or 1)
        return round(value, 2) if value > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def classify_ffprobe_error(stderr: str) -> str:
    s = stderr.lower()
    if "401" in s or "unauthorized" in s:
        return "auth"
    if "404" in s or "not found" in s or "454" in s or "session not found" in s:
        return "not_found"
    if "connection refused" in s or "no route" in s or "network is unreachable" in s:
        return "unreachable"
    if "timed out" in s or "timeout" in s:
        return "timeout"
    return "other"


async def run_ffprobe(url: str, timeout: float = 15.0) -> FfprobeResult:
    exe = shutil.which("ffprobe")
    if exe is None:
        return FfprobeResult(False, error_kind="unavailable", message="ffprobe tidak tersedia")
    args = [exe, "-v", "error", "-hide_banner"]
    if url.startswith("rtsp://"):
        args += ["-rtsp_transport", "tcp", "-timeout", "5000000"]
    args += ["-analyzeduration", "3000000", "-probesize", "3000000",
             "-show_entries", "stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate",
             "-of", "json", url]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return FfprobeResult(False, error_kind="timeout", message="Kamera tidak menjawab (timeout)")

    stderr = redact(err.decode(errors="replace")).strip()
    if proc.returncode != 0:
        return FfprobeResult(False, error_kind=classify_ffprobe_error(stderr),
                             message=stderr.splitlines()[-1][:300] if stderr else "ffprobe gagal")
    try:
        streams = json.loads(out.decode() or "{}").get("streams", [])
    except json.JSONDecodeError:
        return FfprobeResult(False, error_kind="other", message="Output ffprobe tidak terbaca")
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        return FfprobeResult(False, error_kind="other", message="Tidak ada stream video")
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return FfprobeResult(True, info=StreamInfo(
        codec=video.get("codec_name"),
        width=video.get("width"),
        height=video.get("height"),
        fps=_parse_fps(video.get("avg_frame_rate")) or _parse_fps(video.get("r_frame_rate")),
        audio_codec=audio.get("codec_name") if audio else None,
    ))


async def tcp_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True


FfprobeFn = Callable[[str], Awaitable[FfprobeResult]]
PortCheckFn = Callable[[str, int], Awaitable[bool]]


class Go2rtcProbe:
    """Membuat stream sementara di go2rtc (di dalam Frigate) untuk sumber non-RTSP."""

    def __init__(self, frigate: Any, rtsp_base: str) -> None:
        self.frigate = frigate
        self.rtsp_base = rtsp_base.rstrip("/")

    async def probe(self, name: str, src: str, ffprobe: FfprobeFn) -> FfprobeResult:
        try:
            await self.frigate.go2rtc_add_stream(name, src)
        except Exception as exc:  # noqa: BLE001 — pesan dikembalikan ke wizard
            return FfprobeResult(False, error_kind="other",
                                 message=f"go2rtc Frigate tidak bisa dihubungi ({type(exc).__name__})")
        try:
            return await ffprobe(f"{self.rtsp_base}/{name}")
        finally:
            try:
                await self.frigate.go2rtc_delete_stream(name)
            except Exception:  # noqa: BLE001
                log.warning("Gagal menghapus stream uji %s dari go2rtc", name)


class Prober:
    def __init__(
        self,
        ffprobe: FfprobeFn = run_ffprobe,
        port_check: PortCheckFn = tcp_open,
        onvif_factory: Callable[..., OnvifClient] = OnvifClient,
        go2rtc: Go2rtcProbe | None = None,
    ) -> None:
        self.ffprobe = ffprobe
        self.port_check = port_check
        self.onvif_factory = onvif_factory
        self.go2rtc = go2rtc

    async def run(self, row: Any, creds: Credentials) -> ProbeReport:
        if row["source_type"] in ("tapo", "tuya"):
            return await self._probe_go2rtc(row, creds)
        return await self._probe_rtsp_onvif(row, creds)

    # ------------------------------------------------------------------ RTSP / ONVIF
    async def _probe_rtsp_onvif(self, row: Any, creds: Credentials) -> ProbeReport:
        host = row["host"]
        report = ProbeReport(success=False, summary="")

        onvif_ports = [row["onvif_port"]] if row["onvif_port"] else list(ONVIF_PORTS)
        rtsp_ports = list(dict.fromkeys([row["rtsp_port"], *RTSP_FALLBACK_PORTS]))
        ports = list(dict.fromkeys(rtsp_ports + onvif_ports + [443]))
        open_flags = await asyncio.gather(*(self.port_check(host, p) for p in ports))
        open_ports = {p for p, ok in zip(ports, open_flags) if ok}

        if not open_ports:
            report.steps.append(Step("network", "Jaringan", False,
                                     f"Tidak ada port yang terbuka di {host}. Cek IP, kamera menyala, "
                                     "dan server satu jaringan dengan kamera."))
            report.summary = "Kamera tidak terjangkau dari server"
            return report
        report.steps.append(Step("network", "Jaringan", True,
                                 "Port terbuka: " + ", ".join(str(p) for p in sorted(open_ports))))

        rtsp_port = next((p for p in rtsp_ports if p in open_ports), None)
        onvif_port = next((p for p in onvif_ports if p in open_ports), None)
        candidates: list[tuple[str, str | None]] = []
        if row["main_path"]:
            candidates.append((row["main_path"], row["sub_path"]))

        # ---- ONVIF
        if onvif_port is None:
            report.steps.append(Step("onvif", "ONVIF", None, "Port ONVIF tidak terbuka — dilewati"))
        else:
            try:
                client = self.onvif_factory(host, onvif_port, creds.username, creds.password)
                streams = await client.streams()
                streams.sort(key=lambda s: (s.profile.width or 0) * (s.profile.height or 0),
                             reverse=True)
                if streams:
                    main = streams[0]
                    sub = streams[-1] if len(streams) > 1 else None
                    candidates.insert(0, (main.path, sub.path if sub else None))
                    if main.port in open_ports:
                        rtsp_port = main.port
                    report.discovered["onvif_port"] = onvif_port
                    report.steps.append(Step(
                        "onvif", "ONVIF", True,
                        f"{len(streams)} profil ditemukan di port {onvif_port}"))
                else:
                    report.steps.append(Step("onvif", "ONVIF", False,
                                             "ONVIF menjawab tetapi tidak memberi URL RTSP"))
            except OnvifError as exc:
                report.steps.append(Step("onvif", "ONVIF", False, str(exc)))
                if exc.auth_failed:
                    report.summary = ("Username/password ditolak kamera. Untuk Tapo, pakai "
                                      "'Camera Account' dari aplikasi Tapo, bukan akun cloud.")
                    return report

        # ---- RTSP
        if rtsp_port is None:
            report.steps.append(Step("rtsp", "RTSP", False,
                                     "Port RTSP (554/8554) tidak terbuka. Kamera ini kemungkinan tidak "
                                     "mendukung RTSP — lihat jalur alternatif di docs/CAMERAS.md."))
            report.summary = "RTSP tidak tersedia"
            if row["brand"] == "tplink" and 443 in open_ports:
                report.warnings.append("Coba jenis sumber 'tapo' (protokol lokal Tapo lewat go2rtc).")
            return report

        brand = row["brand"] if row["brand"] in PATH_CANDIDATES else "other"
        for cand in PATH_CANDIDATES[brand]:
            if cand not in candidates:
                candidates.append(cand)

        attempts = 0
        main_found: tuple[str, StreamInfo] | None = None
        sub_hint: str | None = None
        last_error = ""
        for main_path, sub_path in candidates:
            if attempts >= MAX_RTSP_GUESSES:
                break
            attempts += 1
            url = build_sources({**dict(row), "rtsp_port": rtsp_port, "source_type": "rtsp"},
                                creds, main_path=main_path).main
            res = await self.ffprobe(url)
            if res.ok and res.info:
                main_found, sub_hint = (main_path, res.info), sub_path
                break
            last_error = res.message or ""
            if res.error_kind == "auth":
                report.steps.append(Step("rtsp", "RTSP", False,
                                         "Kamera menolak username/password (401). Uji dihentikan agar "
                                         "akun kamera tidak terkunci."))
                report.summary = "Username/password RTSP salah"
                return report
            if res.error_kind in ("unavailable",):
                report.steps.append(Step("rtsp", "RTSP", False, res.message or "ffprobe tidak ada"))
                report.summary = "Uji RTSP tidak bisa dijalankan di server ini"
                return report

        if main_found is None:
            report.steps.append(Step("rtsp", "RTSP", False,
                                     f"Tidak menemukan path stream setelah {attempts} percobaan. "
                                     f"Terakhir: {last_error or '-'}"))
            report.summary = "Path RTSP tidak ditemukan — isi path manual bila tahu dari manual kamera"
            return report

        main_path, main_info = main_found
        report.discovered.update(
            main_path=main_path, rtsp_port=rtsp_port,
            main_resolution=main_info.resolution, main_codec=main_info.codec,
        )
        report.steps.append(Step("rtsp_main", "Main stream", True,
                                 _describe(main_path, main_info)))

        # ---- Sub stream (opsional, tapi sangat disarankan)
        if sub_hint:
            url = build_sources({**dict(row), "rtsp_port": rtsp_port, "source_type": "rtsp"},
                                creds, main_path=sub_hint).main
            res = await self.ffprobe(url)
            if res.ok and res.info:
                report.discovered.update(sub_path=sub_hint, sub_resolution=res.info.resolution,
                                         sub_codec=res.info.codec)
                report.steps.append(Step("rtsp_sub", "Sub stream", True, _describe(sub_hint, res.info)))
                _sub_warnings(report, res.info)
            else:
                report.steps.append(Step("rtsp_sub", "Sub stream", False,
                                         res.message or "Sub stream tidak bisa dibuka"))
        if "sub_path" not in report.discovered:
            report.warnings.append(
                "Tanpa sub stream, live view & deteksi memakai main stream (beban CPU lebih tinggi).")

        if candidates and report.discovered.get("onvif_port") and main_path == candidates[0][0]:
            report.discovered["source_type"] = "onvif"
        _main_warnings(report, main_info)
        report.success = True
        report.summary = "Kamera kompatibel — siap diaktifkan"
        return report

    # ------------------------------------------------------------------ tapo:// / tuya://
    async def _probe_go2rtc(self, row: Any, creds: Credentials) -> ProbeReport:
        report = ProbeReport(success=False, summary="")
        kind = "Tapo (go2rtc)" if row["source_type"] == "tapo" else "Tuya cloud (go2rtc)"
        if self.go2rtc is None:
            report.steps.append(Step("go2rtc", kind, False, "go2rtc tidak tersedia"))
            report.summary = "Uji tidak bisa dijalankan"
            return report
        if row["source_type"] == "tapo":
            reachable = await self.port_check(row["host"], 443)
            report.steps.append(Step("network", "Jaringan", reachable,
                                     "Port 443 Tapo terbuka" if reachable else "Port 443 Tapo tertutup"))
            if not reachable:
                report.summary = "Kamera tidak terjangkau"
                return report
        try:
            sources = build_sources(row, creds)
        except ValueError as exc:
            report.steps.append(Step("config", "Konfigurasi", False, str(exc)))
            report.summary = str(exc)
            return report

        name = f"probe_{row['slug']}"
        main = await self.go2rtc.probe(name, sources.main, self.ffprobe)
        if not main.ok or not main.info:
            report.steps.append(Step("go2rtc_main", kind, False, main.message or "Gagal"))
            report.summary = "Stream tidak bisa dibuka lewat go2rtc"
            return report
        report.discovered.update(main_resolution=main.info.resolution, main_codec=main.info.codec)
        report.steps.append(Step("go2rtc_main", f"{kind} main", True, _describe(None, main.info)))
        if sources.sub:
            sub = await self.go2rtc.probe(name + "_sub", sources.sub, self.ffprobe)
            if sub.ok and sub.info:
                report.discovered.update(sub_resolution=sub.info.resolution, sub_codec=sub.info.codec)
                report.steps.append(Step("go2rtc_sub", f"{kind} sub", True, _describe(None, sub.info)))
                _sub_warnings(report, sub.info)
            else:
                report.steps.append(Step("go2rtc_sub", f"{kind} sub", False, sub.message or "Gagal"))
        if row["source_type"] == "tuya":
            report.warnings.append("Sumber Tuya melewati cloud: rekaman berhenti saat internet putus.")
        _main_warnings(report, main.info)
        report.success = True
        report.summary = "Kamera kompatibel lewat go2rtc — siap diaktifkan"
        return report


def _describe(path: str | None, info: StreamInfo) -> str:
    parts = [p for p in (path, (info.codec or "?").upper(), info.resolution,
                         f"{info.fps:g} fps" if info.fps else None,
                         f"audio {info.audio_codec}" if info.audio_codec else "tanpa audio") if p]
    return " · ".join(parts)


def _main_warnings(report: ProbeReport, info: StreamInfo) -> None:
    if info.codec == "hevc":
        report.warnings.append(
            "Main stream H.265: rekaman aman, tetapi playback di sebagian browser (mis. Chrome di "
            "Windows tanpa dukungan HEVC) bisa gagal. Safari iPhone mendukung H.265.")


def _sub_warnings(report: ProbeReport, info: StreamInfo) -> None:
    if info.width and info.width > 1280:
        report.warnings.append(
            f"Sub stream cukup besar ({info.resolution}); deteksi akan lebih berat. "
            "Turunkan resolusi sub stream di aplikasi kamera bila bisa.")
