"""Irisan 3: overflow + diferensial acak tiga arah."""
import os
import random
import sqlite3
import tempfile

from penulisku import BasisDataBaru
from sqliteku import BasisData

cek = 0


def periksa(kondisi, pesan):
    global cek
    cek += 1
    assert kondisi, pesan


# --- overflow: muatan jauh lebih besar dari halaman ---
db = BasisDataBaru(1024)
db.buat_tabel("dok", "CREATE TABLE dok (judul TEXT, isi TEXT, "
                     "lampiran BLOB)")
teks_besar = "Lorem ipsum dolor sit amet. " * 400      # 11.200 byte
blob_besar = bytes(range(256)) * 20                    # 5.120 byte
db.sisip("dok", 1, ("kecil", "halo", b"x"))
db.sisip("dok", 2, ("raksasa", teks_besar, blob_besar))
db.sisip("dok", 3, ("sesudah", "dunia", b"y"))
mentah = db.render()
with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
    f.write(mentah)
    path = f.name
try:
    con = sqlite3.connect(path)
    periksa(con.execute("PRAGMA integrity_check").fetchone()[0]
            == "ok", "integrity overflow")
    b = con.execute(
        "SELECT judul, isi, lampiran FROM dok WHERE rowid = 2"
    ).fetchone()
    periksa(b == ("raksasa", teks_besar, blob_besar),
            "isi overflow utuh via sqlite3")
    periksa(con.execute(
        "SELECT isi FROM dok WHERE rowid = 3").fetchone()[0] == "dunia",
        "baris sesudah overflow")
    con.close()
finally:
    os.unlink(path)
baca = BasisData(mentah)
baris_dok = {b["_rowid_"]: b for b in baca.baca_tabel("dok")}
periksa(baris_dok[2]["isi"] == teks_besar, "overflow via pembaca 30")
periksa(baris_dok[2]["lampiran"] == blob_besar, "blob via pembaca 30")

# --- diferensial acak: penulis ini vs sqlite3 vs pembaca 30 ---
acak = random.Random(2026)


def nilai_acak():
    p = acak.random()
    if p < 0.15:
        return None
    if p < 0.45:
        return acak.choice([0, 1, -1, 127, -128, 32767, -32768,
                            2**31 - 1, -2**31, 2**62, -2**62,
                            acak.randint(-10**6, 10**6)])
    if p < 0.60:
        return acak.uniform(-1e6, 1e6)
    if p < 0.85:
        return "".join(acak.choice("abcXYZ 09éü—")
                       for _ in range(acak.randint(0, 40)))
    return bytes(acak.randrange(256) for _ in range(acak.randint(0, 30)))


for ukuran in (512, 1024, 4096):
    db = BasisDataBaru(ukuran)
    db.buat_tabel("acak", "CREATE TABLE acak (a, b, c)")
    data = {}
    for rowid in acak.sample(range(1, 3000), 400):
        data[rowid] = (nilai_acak(), nilai_acak(), nilai_acak())
    for rowid, nilai in data.items():
        db.sisip("acak", rowid, nilai)
    mentah = db.render()
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        f.write(mentah)
        path = f.name
    try:
        con = sqlite3.connect(path)
        periksa(con.execute("PRAGMA integrity_check").fetchone()[0]
                == "ok", f"integrity acak {ukuran}")
        baca_sqlite = con.execute(
            "SELECT rowid, a, b, c FROM acak ORDER BY rowid").fetchall()
        con.close()
    finally:
        os.unlink(path)
    harapan = [(r,) + data[r] for r in sorted(data)]
    periksa(baca_sqlite == harapan, f"diferensial sqlite3 @{ukuran}")
    baris30 = BasisData(mentah).baca_tabel("acak")
    cocok = all(
        (b["_rowid_"], b["a"], b["b"], b["c"]) == h
        for b, h in zip(baris30, harapan)) and len(baris30) == len(harapan)
    periksa(cocok, f"diferensial pembaca 30 @{ukuran}")

print(f"IRISAN 3 LULUS: {cek} cek")
