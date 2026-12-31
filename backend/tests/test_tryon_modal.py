"""Unit tests for the Modal-hosted CatVTON path (no network)."""

import base64

from app.ai import tryon
from app.ai.tryon import RealTryOnService


class _Resp:
    ok = True
    status_code = 200
    content = b"png-bytes"
    text = ""


def test_modal_path_used_when_url_set(monkeypatch):
    sent = {}

    def fake_post(url, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers)
        return _Resp()

    monkeypatch.setattr(tryon.settings, "catvton_modal_url", "https://example.modal.run")
    monkeypatch.setattr(tryon.settings, "modal_proxy_key", "wk-1")
    monkeypatch.setattr(tryon.settings, "modal_proxy_secret", "ws-1")
    monkeypatch.setattr(tryon.requests, "post", fake_post)

    out = RealTryOnService().generate_tryon(b"person", [(b"shirt", "top")])

    assert out == b"png-bytes"
    assert sent["url"] == "https://example.modal.run"
    assert base64.b64decode(sent["json"]["garment"]) == b"shirt"
    assert sent["json"]["cloth_type"] == "upper"
    assert sent["headers"] == {"Modal-Key": "wk-1", "Modal-Secret": "ws-1"}


def test_modal_outfit_applied_in_sequence(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append(json["cloth_type"])
        return _Resp()

    monkeypatch.setattr(tryon.settings, "catvton_modal_url", "https://example.modal.run")
    monkeypatch.setattr(tryon.requests, "post", fake_post)

    RealTryOnService().generate_tryon(b"person", [(b"t", "top"), (b"j", "bottom"), (b"s", "shoes")])
    assert calls == ["upper", "lower"]
