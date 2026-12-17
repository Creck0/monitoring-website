"""
Mengisi database DEMO dengan topologi contoh, riwayat pemeriksaan, dan
seorang teknisi fiktif, agar semua fitur dapat didemokan tanpa
perangkat fisik.

Pemakaian:
    python seed_demo.py                 # membuat demo.db
    # lalu jalankan aplikasi dalam mode simulasi:
    #   Linux/macOS : NETMON_DB=demo.db NETMON_SIMULATE=1 python app.py
    #   Windows     : set NETMON_DB=demo.db && set NETMON_SIMULATE=1 && python app.py

Database asli (monitoring.db) tidak disentuh.
"""

import os
import sys
from datetime import datetime, timedelta

# Arahkan ke database demo sebelum modul db diimpor.
os.environ.setdefault("NETMON_DB", "demo.db")
os.environ["NETMON_SIMULATE"] = "1"
# Password akun admin khusus database demo (db.py membuat acak bila kosong).
os.environ.setdefault("ADMIN_PASSWORD", "admin123")

from monitoring import db                      # noqa: E402
from monitoring.pinger import determine_status, ping_device  # noqa: E402
from monitoring.diagnostics import diagnose, store_diagnosis  # noqa: E402

# nama, ip, jenis, gedung, lantai, ruangan, nama induk, keterangan
DEVICES = [
    ("Router Utama MikroTik", "192.168.1.1", "Router",
     "Gedung A", "Lantai 1", "Ruang Server", None, "Gateway utama"),
    ("Switch Distribusi Lt.1", "192.168.1.2", "Switch",
     "Gedung A", "Lantai 1", "Ruang Panel", "Router Utama MikroTik",
     "Distribusi lantai 1"),
    ("AP Ruang Rapat", "192.168.1.10", "Access Point",
     "Gedung A", "Lantai 2", "Ruang Rapat", "Switch Distribusi Lt.1", None),
    ("AP Ruang Pelayanan", "192.168.1.11", "Access Point",
     "Gedung B", "Lantai 1", "Ruang Pelayanan", "Switch Distribusi Lt.1",
     None),
    ("AP Lobby", "192.168.1.12", "Access Point",
     "Gedung A", "Lantai 1", "Lobby", "Router Utama MikroTik", None),
    ("Server Aplikasi", "192.168.1.30", "Server",
     "Gedung A", "Lantai 1", "Ruang Server", "Router Utama MikroTik", None),
]

HISTORY_CHECKS = 30      # jumlah riwayat pemeriksaan per perangkat
STEP_SECONDS = 10


def main(reset=True):
    if reset and os.path.exists(db.DATABASE):
        os.remove(db.DATABASE)

    db.init_database()

    connection = db.get_db()
    now = datetime.now()
    ids = {}

    for (name, ip, kind, building, floor, room,
         parent, note) in DEVICES:
        cursor = connection.execute(
            """
            INSERT INTO devices
            (location, ip_address, description, device_type,
             building, floor, room, parent_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, ip, note, kind, building, floor, room,
             ids.get(parent)),
        )
        ids[name] = cursor.lastrowid

    # Riwayat pemeriksaan (dibangkitkan dari skenario simulasi)
    for name, ip, *_ in DEVICES:
        device_id = ids[name]
        last = None

        for step in range(HISTORY_CHECKS, 0, -1):
            moment = (now - timedelta(seconds=step * STEP_SECONDS))
            moment = moment.strftime("%Y-%m-%d %H:%M:%S")

            measurement = ping_device(ip)
            status = determine_status(measurement)
            last = (status, measurement, moment)

            connection.execute(
                """
                INSERT INTO monitoring_logs
                (device_id, status, latency, packet_loss, jitter,
                 checked_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (device_id, status, measurement["latency"],
                 measurement["packet_loss"], measurement["jitter"],
                 moment),
            )

        status, measurement, moment = last
        connection.execute(
            """
            UPDATE devices SET status=?, latency=?, packet_loss=?,
                   jitter=?, checked_at=? WHERE id=?
            """,
            (status, measurement["latency"], measurement["packet_loss"],
             measurement["jitter"], moment, device_id),
        )

    connection.commit()

    # Diagnosa awal agar dashboard langsung terisi
    for device_id in ids.values():
        diagnosis = diagnose(device_id, connection)
        if diagnosis:
            store_diagnosis(connection, device_id, diagnosis)

    # Teknisi fiktif (bukan data pribadi)
    connection.execute(
        "INSERT INTO technicians (name, phone, created_at) VALUES (?, ?, ?)",
        ("Teknisi Jaringan (Demo)", "081200000000", db.current_time()),
    )

    connection.commit()
    connection.close()

    print(f"[DEMO] Database demo dibuat: {db.DATABASE}")
    print(f"[DEMO] {len(DEVICES)} perangkat, "
          f"{HISTORY_CHECKS} riwayat per perangkat.")
    print("[DEMO] Jalankan: NETMON_DB=demo.db NETMON_SIMULATE=1 python app.py")
    print("[DEMO] Login   : admin / " + os.environ["ADMIN_PASSWORD"])


if __name__ == "__main__":
    main(reset="--keep" not in sys.argv)