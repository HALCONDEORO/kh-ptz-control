"""Production layout editor: real-master semantics on synthetic data only."""
import json
import threading
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

import pytest

from application import layout_gate
from application.layout_service import LayoutService
from application.production_layout_editor import ProductionLayoutEditor, reconcile_names
from application.session_service import SessionService
from application.web_layout_editor import EditorError
from runtime import layout_editor
from runtime.web_layout_editor_lan import build_lan_server

ROOT = Path(__file__).resolve().parents[1]


def seat(identity, preset=0, x=100, y=200, label=None):
    return {"id": identity, "label": label or identity, "preset": preset,
            "camera_role": "comments", "x": x, "y": y, "row": None, "column": None,
            "type": "delegate", "visible": True, "locked": False, "calibrated": False}


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("KHPTZ_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KHPTZ_CONFIG_DIR", str(tmp_path / "config"))
    return tmp_path


@pytest.fixture
def editor(data):
    service = ProductionLayoutEditor(data)
    service.initialize()
    return service


def save(editor, seats):
    lease = editor.acquire("a")
    current = editor.read("a")
    current["document"]["seats"] = seats
    return editor.save("a", current["revision"], current["document"], lease["generation"])


def names(data, seats=None):
    path = data / "seat_names.json"
    if seats is not None:
        path.write_text(json.dumps({"names": ["Ana"], "seats": seats}))
    return json.loads(path.read_text())["seats"]


def test_edits_the_master_the_operator_app_reads_and_keeps_exact_copy(editor, data):
    old = editor.path.read_bytes()
    result = save(editor, [seat("new-1", 4, label="A1")])
    assert editor.path == data / "room_layout.json"
    assert (data / "layout_history" / result["backup"]).read_bytes() == old
    loaded = LayoutService(data / "room_layout.json").load()
    assert [(s.id, s.label, s.preset) for s in loaded.seats] == [("new-1", "A1", 4)]


def test_initialize_never_replaces_a_corrupt_master(data):
    (data / "room_layout.json").write_text("{broken")
    with pytest.raises(ValueError):
        ProductionLayoutEditor(data).initialize()
    assert (data / "room_layout.json").read_text() == "{broken"


@pytest.mark.parametrize("seats, code", [
    ([seat("a", 1)], "reserved_preset"),
    ([seat("a", 132)], "reserved_preset"),
    ([seat("2")], "reserved_preset"),
    ([seat("a", 5), {**seat("b", 5), "camera_role": "platform"}], "duplicate_preset"),
    ([seat("a", x=1400)], "outside_layout"),
])
def test_rejects_layouts_the_operator_app_cannot_use(editor, seats, code):
    before = editor.path.read_bytes()
    with pytest.raises(EditorError) as error:
        save(editor, seats)
    assert error.value.code == code
    assert editor.path.read_bytes() == before


def test_calibration_is_never_inherited(editor):
    result = save(editor, [{**seat("a", 4), "calibrated": True}])
    assert result["document"]["seats"][0]["calibrated"] is False


def test_names_follow_stable_identity(editor, data):
    # Legacy numeric keys from the default layout; seat "5" is removed and its
    # memory is reused by a new seat, which must not inherit the name.
    names(data, {"4": "Ana", "5": "Luis", "1": "Chair"})
    keep = next(s for s in editor.read("x")["document"]["seats"] if s["id"] == "4")
    result = save(editor, [{**keep, "preset": 20}, seat("new", 5)])
    assert names(data) == {"4": "Ana", "1": "Chair"}
    assert result["released_names"] == ["Luis"]
    assert any(data.glob("layout_history/*.seat_names.*.json"))


def test_reconcile_is_idempotent_and_keeps_unknown_keys():
    old = {"seats": [seat("uuid-a", 7)]}
    new = {"seats": [seat("uuid-a", 9)]}
    once, _ = reconcile_names({"7": "Ana", "99": "Ghost"}, old, new)
    assert once == {"uuid-a": "Ana", "99": "Ghost"}
    assert reconcile_names(once, new, new) == (once, [])


def test_failed_publication_restores_names(editor, data, monkeypatch):
    names(data, {"5": "Luis"})
    before = editor.path.read_bytes()
    monkeypatch.setattr(editor._service, "save", lambda layout: False)
    with pytest.raises(EditorError, match="save_failed"):
        save(editor, [])
    assert names(data) == {"5": "Luis"}
    assert editor.path.read_bytes() == before


def test_unreadable_names_block_the_save(editor, data):
    (data / "seat_names.json").write_text("nope")
    with pytest.raises(EditorError, match="seat_names_unreadable"):
        save(editor, [])


class _Port:
    def __getattr__(self, name):
        return lambda *a, **k: None


def test_session_blocks_saving_until_it_ends(editor):
    session = SessionService(_Port())
    session.start()
    try:
        with pytest.raises(EditorError) as error:
            save(editor, [])
        assert error.value.code == "session_active"
    finally:
        session.end()
    assert save(editor, [])["saved"]


def test_session_starting_mid_save_waits_for_publication(editor, data, monkeypatch):
    real = editor._service.save
    seen = []

    def publishing(layout):
        seen.append(layout_gate.try_lock(data / layout_gate.SESSION_LOCK, shared=True))
        return real(layout)

    monkeypatch.setattr(editor._service, "save", publishing)
    assert save(editor, [])["saved"]
    assert seen == [None]  # A session cannot take the lock while publishing.


def test_session_started_after_the_draft_blocks_it(editor):
    lease = editor.acquire("a")
    current = editor.read("a")
    session = SessionService(_Port())
    session.start()
    try:
        with pytest.raises(EditorError, match="session_active"):
            editor.save("a", current["revision"], current["document"], lease["generation"])
    finally:
        session.clear_runtime_state()


def test_standalone_editor_refuses_while_operator_app_runs(editor, data):
    app = layout_gate.try_lock(data / layout_gate.APP_LOCK, shared=True)
    try:
        with pytest.raises(EditorError, match="operator_app_running"):
            save(editor, [])
        hosted = ProductionLayoutEditor(data, standalone=False)
        assert save(hosted, [])["saved"]
    finally:
        layout_gate.release(app)


def test_closed_editor_cannot_publish(editor):
    lease = editor.acquire("a")
    current = editor.read("a")
    editor.close()
    with pytest.raises(EditorError, match="editor_closed"):
        editor.save("a", current["revision"], current["document"], lease["generation"])


def test_editor_never_imports_cameras_or_dispatch():
    for name in ("application/production_layout_editor.py", "application/layout_gate.py",
                 "runtime/layout_editor.py", "application/web_layout_editor.py",
                 "runtime/web_layout_editor.py"):
        source = (ROOT / name).read_text()
        for forbidden in ("ptz.", "camera_port", "visca", "CameraManager", "adapters."):
            assert forbidden not in source, (name, forbidden)


@pytest.fixture
def host(data, monkeypatch):
    monkeypatch.setattr(layout_editor, "admin_secret_configured", lambda: True)
    with __import__("socket").socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = layout_editor.EditorHost(
        standalone=False, port=port, authenticator=lambda value: value == "synthetic")
    server.start()
    yield server
    server.stop()


def client(url):
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    opener.open(url + "/", timeout=3).read()

    def call(path, body=None, origin=url, headers=None):
        request = urllib.request.Request(
            url + "/api/" + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"X-KH-Editor": "1", "X-KH-Tab": "t" * 36, "Origin": origin,
                     "Content-Type": "application/json", **(headers or {})})
        try:
            with opener.open(request, timeout=3) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    return call


def test_host_requires_admin_origin_host_and_csrf_header(host):
    call = client(host.url)
    assert call("layout")[0] == 401
    assert call("state")[1]["production"] is True
    assert call("login", {"password": "synthetic"}, origin="http://evil")[0] == 403
    assert call("login", {"password": "synthetic"}, headers={"X-KH-Editor": "0"})[0] == 403
    assert call("login", {"password": "synthetic"}, headers={"Host": "evil"})[0] == 403
    assert call("login", {"password": "synthetic"})[0] == 200
    assert call("layout")[0] == 200


def test_host_limits_login_attempts(host):
    call = client(host.url)
    codes = [call("login", {"password": "bad"})[0] for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_one_server_owns_the_master_and_reports_changes(host):
    second = layout_editor.EditorHost(standalone=False, port=host.port + 1)
    with pytest.raises(ValueError, match="already running"):
        second.start()
    assert host.stop() is False


def test_host_refuses_without_admin_password(data, monkeypatch):
    monkeypatch.setattr(layout_editor, "admin_secret_configured", lambda: False)
    with pytest.raises(ValueError, match="administrator"):
        layout_editor.EditorHost(standalone=False).start()


def test_lan_settings_are_strict_and_never_all_interfaces(tmp_path):
    assert layout_editor.lan_settings(tmp_path) is None
    (tmp_path / "layout_editor.json").write_text('{"bind": "0.0.0.0"}')
    with pytest.raises(ValueError):
        layout_editor.lan_settings(tmp_path)
    for address in ("0.0.0.0", "8.8.8.8"):
        with pytest.raises(ValueError):
            build_lan_server(None, address=address, port=8766, certificate="x",
                             private_key="y", authenticator=None)


def test_loopback_thread_is_gone_after_stop(host):
    host.stop()
    for t in threading.enumerate():
        if t.name == "LayoutEditor":
            t.join(2)
    assert not [t for t in threading.enumerate() if t.name == "LayoutEditor" and t.is_alive()]
