"""
Simulasi jaringan untuk demo, dokumentasi, dan pengujian.

Aktif bila environment variable NETMON_SIMULATE=1. Pada mode ini
ping dan traceroute tidak dikirim ke jaringan; hasilnya dibangkitkan
dari skenario di bawah. Semua perangkat yang tidak ada dalam skenario
diperlakukan tidak terjangkau (OFFLINE).

Skenario sengaja mencakup semua kondisi yang perlu didemokan:
  - ONLINE          : Router Utama, AP Lobby
  - SLOW (latency)  : Switch Distribusi Lt.1, AP Ruang Rapat
  - SLOW (loss)     : Server Aplikasi (packet loss 25%)
  - OFFLINE         : AP Ruang Pelayanan (induknya sedang lambat)
"""

import random

# lost   : jumlah paket yang hilang dari 4 paket per pemeriksaan
# latency/jitter : rata-rata dan simpangan baku RTT (ms)
# trace  : daftar hop (ip, rtt_ms); rtt None = hop tidak merespons
SCENARIOS = {
    "192.168.1.1": {
        "latency": 2.1, "jitter": 0.3, "lost": 0,
        "trace": [("192.168.1.1", 2.1)],
    },
    "192.168.1.2": {
        "latency": 64.6, "jitter": 3.0, "lost": 0,
        "trace": [("192.168.1.1", 2.1), ("192.168.1.2", 64.6)],
    },
    "192.168.1.10": {
        "latency": 148.6, "jitter": 8.0, "lost": 0,
        "trace": [
            ("192.168.1.1", 2.1),
            ("192.168.1.2", 64.6),
            ("192.168.1.10", 148.6),
        ],
    },
    "192.168.1.11": {
        "latency": None, "jitter": 0.0, "lost": 4,
        "trace": [
            ("192.168.1.1", 2.1),
            ("192.168.1.2", 64.6),
            (None, None),
            (None, None),
        ],
    },
    "192.168.1.12": {
        "latency": 8.4, "jitter": 0.8, "lost": 0,
        "trace": [("192.168.1.1", 2.1), ("192.168.1.12", 8.4)],
    },
    "192.168.1.30": {
        "latency": 3.5, "jitter": 0.5, "lost": 1,
        "trace": [("192.168.1.1", 2.1), ("192.168.1.30", 3.5)],
    },
}


def simulated_samples(ip_address, count=4):
    """Daftar RTT (ms) seperti yang akan dibaca dari keluaran ping."""

    scenario = SCENARIOS.get(ip_address)

    if not scenario:
        return []

    received = max(0, count - scenario["lost"])

    if received == 0 or scenario["latency"] is None:
        return []

    return [
        round(max(0.1, random.gauss(
            scenario["latency"], scenario["jitter"]
        )), 2)
        for _ in range(received)
    ]


def simulated_traceroute(ip_address):
    """Teks keluaran traceroute (format Linux) untuk IP tujuan."""

    scenario = SCENARIOS.get(ip_address)

    if not scenario:
        return "traceroute to %s\n 1  * * *\n" % ip_address

    lines = ["traceroute to %s, 15 hops max" % ip_address]

    for number, (ip, rtt) in enumerate(scenario["trace"], start=1):
        if ip is None:
            lines.append(f" {number}  * *")
        else:
            lines.append(f" {number}  {ip}  {rtt} ms  {rtt} ms")

    return "\n".join(lines) + "\n"