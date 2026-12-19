"""Klien ONVIF minimal: menemukan URL RTSP main/sub stream.

Hanya tiga operasi: GetCapabilities (alamat layanan Media), GetProfiles, dan
GetStreamUri. Ditulis langsung dengan SOAP + WS-Security UsernameToken
(PasswordDigest) agar tidak menambah dependensi berat. XML dari kamera
diurai dengan defusedxml (aman dari XXE / "billion laughs").
"""

from __future__ import annotations

import base64
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

import httpx
from defusedxml import ElementTree as SafeET

NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
}


class OnvifError(Exception):
    def __init__(self, message: str, auth_failed: bool = False) -> None:
        super().__init__(message)
        self.auth_failed = auth_failed


@dataclass(frozen=True)
class OnvifProfile:
    token: str
    name: str
    encoding: str | None
    width: int | None
    height: int | None


@dataclass(frozen=True)
class OnvifStream:
    profile: OnvifProfile
    uri: str  # URL RTSP dari kamera, TANPA kredensial

    @property
    def path(self) -> str:
        parts = urlsplit(self.uri)
        return parts.path + (f"?{parts.query}" if parts.query else "")

    @property
    def port(self) -> int:
        return urlsplit(self.uri).port or 554


def _security_header(username: str | None, password: str | None) -> str:
    if not username:
        return ""
    nonce = os.urandom(16)
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    digest = base64.b64encode(
        hashlib.sha1(nonce + created.encode() + (password or "").encode()).digest()
    ).decode()
    return (
        '<s:Header><Security s:mustUnderstand="1" xmlns="http://docs.oasis-open.org/wss/2004/01/'
        'oasis-200401-wss-wssecurity-secext-1.0.xsd"><UsernameToken>'
        f"<Username>{escape(username)}</Username>"
        '<Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-'
        f'profile-1.0#PasswordDigest">{digest}</Password>'
        '<Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-'
        f'security-1.0#Base64Binary">{base64.b64encode(nonce).decode()}</Nonce>'
        '<Created xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-'
        f'utility-1.0.xsd">{created}</Created></UsernameToken></Security></s:Header>'
    )


def _envelope(body: str, username: str | None, password: str | None) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<s:Envelope xmlns:s="{NS["s"]}" xmlns:tds="{NS["tds"]}" xmlns:trt="{NS["trt"]}"'
        f' xmlns:tt="{NS["tt"]}">{_security_header(username, password)}'
        f"<s:Body>{body}</s:Body></s:Envelope>"
    )


def parse_media_xaddr(xml: bytes) -> str | None:
    root = SafeET.fromstring(xml)
    node = root.find(".//tt:Media/tt:XAddr", NS)
    return node.text.strip() if node is not None and node.text else None


def parse_profiles(xml: bytes) -> list[OnvifProfile]:
    root = SafeET.fromstring(xml)
    profiles = []
    for p in root.findall(".//trt:Profiles", NS):
        enc = p.find(".//tt:VideoEncoderConfiguration", NS)

        def text(path: str) -> str | None:
            if enc is None:
                return None
            n = enc.find(path, NS)
            return n.text.strip() if n is not None and n.text else None

        w, h = text("tt:Resolution/tt:Width"), text("tt:Resolution/tt:Height")
        name_node = p.find("tt:Name", NS)
        profiles.append(OnvifProfile(
            token=p.get("token", ""),
            name=name_node.text if name_node is not None and name_node.text else p.get("token", ""),
            encoding=text("tt:Encoding"),
            width=int(w) if w and w.isdigit() else None,
            height=int(h) if h and h.isdigit() else None,
        ))
    return [p for p in profiles if p.token]


def parse_stream_uri(xml: bytes) -> str | None:
    root = SafeET.fromstring(xml)
    node = root.find(".//trt:MediaUri/tt:Uri", NS)
    return node.text.strip() if node is not None and node.text else None


class OnvifClient:
    def __init__(self, host: str, port: int, username: str | None, password: str | None,
                 timeout: float = 5.0) -> None:
        self.host, self.port = host, port
        self.username, self.password = username, password
        self._timeout = timeout

    async def _call(self, client: httpx.AsyncClient, url: str, body: str) -> bytes:
        resp = await client.post(
            url,
            content=_envelope(body, self.username, self.password).encode(),
            headers={"Content-Type": "application/soap+xml; charset=utf-8"},
        )
        if resp.status_code in (401, 403) or (
            resp.status_code == 400 and b"NotAuthorized" in resp.content
        ) or b"NotAuthorized" in resp.content:
            raise OnvifError("ONVIF menolak username/password", auth_failed=True)
        if resp.status_code >= 400:
            raise OnvifError(f"ONVIF HTTP {resp.status_code}")
        return resp.content

    async def streams(self) -> list[OnvifStream]:
        hostpart = f"[{self.host}]" if ":" in self.host else self.host
        device_url = f"http://{hostpart}:{self.port}/onvif/device_service"
        async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=False) as client:
            try:
                caps = await self._call(
                    client, device_url,
                    "<tds:GetCapabilities><tds:Category>Media</tds:Category></tds:GetCapabilities>",
                )
                media_url = parse_media_xaddr(caps) or device_url
            except httpx.HTTPError as exc:
                raise OnvifError(f"Layanan ONVIF tidak menjawab ({type(exc).__name__})") from None

            # Jangan ikuti XAddr ke host lain (kamera nakal / salah konfigurasi).
            parts = urlsplit(media_url)
            if parts.hostname != self.host:
                media_url = f"http://{hostpart}:{parts.port or self.port}{parts.path or '/onvif/media_service'}"

            try:
                profiles = parse_profiles(await self._call(client, media_url, "<trt:GetProfiles/>"))
                result: list[OnvifStream] = []
                for prof in profiles[:4]:
                    body = (
                        "<trt:GetStreamUri><trt:StreamSetup><tt:Stream>RTP-Unicast</tt:Stream>"
                        "<tt:Transport><tt:Protocol>RTSP</tt:Protocol></tt:Transport>"
                        f"</trt:StreamSetup><trt:ProfileToken>{escape(prof.token)}</trt:ProfileToken>"
                        "</trt:GetStreamUri>"
                    )
                    uri = parse_stream_uri(await self._call(client, media_url, body))
                    if uri and uri.lower().startswith("rtsp://"):
                        result.append(OnvifStream(profile=prof, uri=_strip_userinfo(uri)))
                return result
            except httpx.HTTPError as exc:
                raise OnvifError(f"Gagal membaca profil ONVIF ({type(exc).__name__})") from None


def _strip_userinfo(uri: str) -> str:
    parts = urlsplit(uri)
    if "@" in parts.netloc:
        return uri.replace(parts.netloc, parts.netloc.rsplit("@", 1)[1], 1)
    return uri
