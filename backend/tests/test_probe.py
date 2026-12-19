from __future__ import annotations

import asyncio

from app.services.cameras import Credentials, redact
from app.services.onvif import OnvifProfile, OnvifStream, parse_profiles, parse_stream_uri
from app.services.probe import FfprobeResult, Prober, StreamInfo, classify_ffprobe_error

CREDS = Credentials(username="user", password="rahasia", tuya=None)


def _row(**kw):
    base = {"id": 1, "slug": "teras", "brand": "tplink", "host": "192.168.1.21",
            "source_type": "rtsp", "rtsp_port": 554, "onvif_port": None,
            "main_path": None, "sub_path": None}
    base.update(kw)
    return base


def _ports(*open_ports):
    async def check(host, port):
        return port in open_ports
    return check


class FakeFfprobe:
    def __init__(self, ok_paths: dict[str, StreamInfo], auth_fail: bool = False) -> None:
        self.ok_paths = ok_paths
        self.auth_fail = auth_fail
        self.urls: list[str] = []

    async def __call__(self, url: str) -> FfprobeResult:
        self.urls.append(url)
        if self.auth_fail:
            return FfprobeResult(False, error_kind="auth", message="401 Unauthorized")
        path = "/" + url.split("/", 3)[3]
        if path in self.ok_paths:
            return FfprobeResult(True, info=self.ok_paths[path])
        return FfprobeResult(False, error_kind="not_found", message="404 Not Found")


def test_tplink_rtsp_paths_found() -> None:
    ff = FakeFfprobe({"/stream1": StreamInfo("h264", 2304, 1296, 15.0, "pcm_alaw"),
                      "/stream2": StreamInfo("h264", 640, 360, 15.0)})
    report = asyncio.run(Prober(ffprobe=ff, port_check=_ports(554)).run(_row(), CREDS))
    assert report.success
    assert report.discovered["main_path"] == "/stream1"
    assert report.discovered["sub_path"] == "/stream2"
    assert report.discovered["main_resolution"] == "2304x1296"
    assert ff.urls[0] == "rtsp://user:rahasia@192.168.1.21:554/stream1"
    result = report.to_result()
    assert "rahasia" not in str(result)


def test_auth_failure_stops_immediately() -> None:
    ff = FakeFfprobe({}, auth_fail=True)
    report = asyncio.run(Prober(ffprobe=ff, port_check=_ports(554)).run(_row(brand="other"), CREDS))
    assert not report.success
    assert len(ff.urls) == 1  # tidak menebak berulang (akun kamera bisa terkunci)
    assert "salah" in report.summary.lower()


def test_unreachable_camera() -> None:
    ff = FakeFfprobe({})
    report = asyncio.run(Prober(ffprobe=ff, port_check=_ports()).run(_row(), CREDS))
    assert not report.success and ff.urls == []
    assert report.steps[0].key == "network" and report.steps[0].ok is False


def test_no_rtsp_port_suggests_tapo() -> None:
    report = asyncio.run(Prober(ffprobe=FakeFfprobe({}), port_check=_ports(443)).run(_row(), CREDS))
    assert not report.success
    assert any("tapo" in w for w in report.warnings)


def test_guess_limit() -> None:
    ff = FakeFfprobe({})
    report = asyncio.run(Prober(ffprobe=ff, port_check=_ports(554)).run(_row(brand="other"), CREDS))
    assert not report.success and len(ff.urls) <= 6


def test_onvif_discovery_used_first() -> None:
    class FakeOnvif:
        def __init__(self, *a):
            pass

        async def streams(self):
            return [
                OnvifStream(OnvifProfile("sub", "sub", "H264", 640, 360),
                            "rtsp://192.168.1.21:554/onvif2"),
                OnvifStream(OnvifProfile("main", "main", "H264", 1920, 1080),
                            "rtsp://192.168.1.21:554/onvif1"),
            ]

    ff = FakeFfprobe({"/onvif1": StreamInfo("hevc", 1920, 1080), "/onvif2": StreamInfo("h264", 640, 360)})
    report = asyncio.run(Prober(ffprobe=ff, port_check=_ports(554, 8000),
                                onvif_factory=FakeOnvif).run(_row(brand="bardi"), CREDS))
    assert report.success
    assert report.discovered["main_path"] == "/onvif1" and report.discovered["sub_path"] == "/onvif2"
    assert report.discovered["onvif_port"] == 8000 and report.discovered["source_type"] == "onvif"
    assert any("H.265" in w for w in report.warnings)


def test_onvif_xml_parsing() -> None:
    profiles_xml = b"""<?xml version="1.0"?>
    <s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
      xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema">
     <s:Body><trt:GetProfilesResponse>
      <trt:Profiles token="profile_1"><tt:Name>mainStream</tt:Name>
       <tt:VideoEncoderConfiguration><tt:Encoding>H264</tt:Encoding>
        <tt:Resolution><tt:Width>2304</tt:Width><tt:Height>1296</tt:Height></tt:Resolution>
       </tt:VideoEncoderConfiguration></trt:Profiles>
      <trt:Profiles token="profile_2"><tt:Name>minorStream</tt:Name></trt:Profiles>
     </trt:GetProfilesResponse></s:Body></s:Envelope>"""
    profiles = parse_profiles(profiles_xml)
    assert [p.token for p in profiles] == ["profile_1", "profile_2"]
    assert profiles[0].width == 2304 and profiles[1].width is None

    uri_xml = b"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
      xmlns:trt="http://www.onvif.org/ver10/media/wsdl" xmlns:tt="http://www.onvif.org/ver10/schema">
      <s:Body><trt:GetStreamUriResponse><trt:MediaUri><tt:Uri>rtsp://192.168.1.21:554/stream1</tt:Uri>
      </trt:MediaUri></trt:GetStreamUriResponse></s:Body></s:Envelope>"""
    assert parse_stream_uri(uri_xml) == "rtsp://192.168.1.21:554/stream1"


def test_onvif_rejects_xml_entities() -> None:
    import pytest
    from defusedxml import EntitiesForbidden

    evil = b"""<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>"""
    with pytest.raises(EntitiesForbidden):
        parse_profiles(evil)


def test_error_classification_and_redaction() -> None:
    assert classify_ffprobe_error("method DESCRIBE failed: 401 Unauthorized") == "auth"
    assert classify_ffprobe_error("method DESCRIBE failed: 404 Not Found") == "not_found"
    assert classify_ffprobe_error("Connection refused") == "unreachable"
    assert redact("rtsp://u:p@1.2.3.4/x failed") == "rtsp://***@1.2.3.4/x failed"
    assert "rahasia" not in redact("tuya://h?device_id=1&client_secret=rahasia")
