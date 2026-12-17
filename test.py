"""
Pengujian otomatis untuk logika inti (tanpa jaringan nyata).

Jalankan:  python -m pytest -q
"""

import os
import sys
import tempfile

# Database sementara + mode simulasi, ditetapkan sebelum modul diimpor.
os.environ["NETMON_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["NETMON_SIMULATE"] = "1"
os.environ["ADMIN_PASSWORD"] = "admin123"   # akun admin untuk tes login
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest  # noqa: E402

from monitoring import notifier, pinger  # noqa: E402
from monitoring.diagnostics import _analyse  # noqa: E402
from monitoring.tracer import analyse_hops, _parse_output  # noqa: E402


def m(latency, loss=0, reachable=True):
    return {"reachable": reachable, "latency": latency, "packet_loss": loss}


# ---------- Penentuan status (Kode 4.1) ----------

@pytest.mark.parametrize("measurement, expected", [
    (m(None, 100, reachable=False), "OFFLINE"),
    (m(2.1), "ONLINE"),
    (m(30.0), "ONLINE"),          # batas atas ONLINE (<= 30 ms)
    (m(30.01), "SLOW"),
    (m(100.0), "SLOW"),
    (m(250.0), "SLOW"),           # > 100 ms tetap SLOW, bukan OFFLINE
    (m(5, 25), "SLOW"),           # ada paket hilang
    (m(5, 50), "OFFLINE"),        # loss >= 50%
])
def test_determine_status(measurement, expected):
    assert pinger.determine_status(measurement) == expected


# ---------- Ping simulasi: packet loss, jitter ----------

def test_packet_loss_dan_jitter_simulasi():
    hasil = pinger.ping_device("192.168.1.30")      # 1 dari 4 paket hilang
    assert hasil["packet_loss"] == 25.0
    assert hasil["reachable"] is True
    assert hasil["jitter"] >= 0


def test_perangkat_tak_dikenal_offline():
    hasil = pinger.ping_device("10.255.255.1")
    assert pinger.determine_status(hasil) == "OFFLINE"


def test_ip_tidak_valid_ditolak():
    assert pinger.ping_device("-c 1 evil")["reachable"] is False


def test_packet_loss_tidak_negatif(monkeypatch):
    # 5 balasan (DUP!) dari 4 paket tidak boleh menghasilkan loss negatif
    monkeypatch.setattr(
        "monitoring.simulation.simulated_samples",
        lambda ip, count=4: [1.0, 1.0, 1.0, 1.0, 1.0],
    )
    assert pinger.ping_device("192.168.1.1")["packet_loss"] == 0.0


# ---------- Traceroute (Kode 4.5) ----------

def test_titik_lambat_sesuai_contoh_laporan():
    hops = [
        {"hop": 1, "latency": 2.1},
        {"hop": 2, "latency": 64.6},
        {"hop": 3, "latency": 148.6},
    ]
    hops, bottleneck = analyse_hops(hops)
    assert [h["delta"] for h in hops] == [2.1, 62.5, 84.0]
    assert bottleneck["hop"] == 3


def test_jalur_sehat_tanpa_bottleneck():
    hops = [{"hop": 1, "latency": 2.0}, {"hop": 2, "latency": 9.0}]
    assert analyse_hops(hops)[1] is None


def test_parse_traceroute_dengan_timeout():
    from monitoring.simulation import simulated_traceroute
    hops = _parse_output(simulated_traceroute("192.168.1.11"))
    assert hops[0]["ip"] == "192.168.1.1"
    assert hops[-1]["timeout"] is True


# ---------- Diagnosa ----------

def _device(status, parent_id=None):
    return {"status": status, "parent_id": parent_id,
            "building": None, "id": 1}


def test_perangkat_unknown_bukan_normal():
    hasil = _analyse(_device("UNKNOWN"), [], [], None, None)
    assert hasil["code"] == "UNKNOWN"


def test_offline_dengan_induk_bermasalah_adalah_uplink():
    parent = {"status": "SLOW", "location": "Switch", "ip_address": "x"}
    hasil = _analyse(_device("OFFLINE", 2), [], [], parent, None)
    assert hasil["code"] == "UPLINK_DOWN"


# ---------- Konfirmasi perubahan status (Kode 4.9) ----------

def test_notifikasi_butuh_dua_pemeriksaan_berturut_turut():
    notifier._state.clear()
    r = lambda s: [{"id": 7, "status": s, "old_status": None}]

    events, _ = notifier._track(r("ONLINE"), now=1000)
    events, _ = notifier._track(r("ONLINE"), now=1010)
    assert events == []                                   # baseline

    events, _ = notifier._track(r("OFFLINE"), now=1020)
    assert events == []                                   # 1x: belum cukup

    events, _ = notifier._track(r("OFFLINE"), now=1030)
    assert len(events) == 1 and events[0][2] == "OFFLINE"


def test_satu_kegagalan_ping_tidak_memicu_pesan():
    notifier._state.clear()
    r = lambda s: [{"id": 8, "status": s, "old_status": None}]
    for t, s in enumerate(["ONLINE", "ONLINE", "OFFLINE", "ONLINE"]):
        events, _ = notifier._track(r(s), now=2000 + t * 10)
        assert events == []


# ---------- Keamanan: open redirect ----------

@pytest.fixture
def app_client():
    import app as web
    web.init_database()
    web.app.config["TESTING"] = True
    return web, web.app.test_client()


@pytest.mark.parametrize("target, expected", [
    ("/laporan", "/laporan"),
    ("https://evil.example", "/"),
    ("//evil.example", "/"),
    ("/\\evil.example", "/"),
    (None, "/"),
])
def test_safe_next(app_client, target, expected):
    web, _ = app_client
    with web.app.test_request_context():
        assert web._safe_next(target) == expected


def test_login_tidak_redirect_ke_luar(app_client):
    web, client = app_client
    r = client.post("/login?next=https://evil.example",
                    data={"username": "admin", "password": "admin123"})
    assert r.status_code == 302
    assert "evil.example" not in r.headers["Location"]