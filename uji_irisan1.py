"""Irisan 1: tulis dasar — sqlite3 asli + pembaca build 30."""
import os
import sqlite3
import tempfile

from penulisku import BasisDataBaru
from sqliteku import BasisData

cek = 0


def periksa(kondisi, pesan):
    global cek
    cek += 1
    assert kondisi, pesan


db = BasisDataBaru(4096)
db.buat_tabel("orang", "CREATE TABLE orang (nama TEXT, umur INTEGER)")
# sisip tak berurutan
db.sisip("orang", 3, ("Citra", 25))
db.sisip("orang", 1, ("Andi", 30))
db.sisip("orang", 2, ("Budi", None))
db.sisip("orang", 4, ("Dewi Lestari — é", -7))
db.sisip("orang", 5, (b"\x00\x01blob", 9999999999))

mentah = db.render()
periksa(mentah[:16] == b"SQLite format 3\x00", "magic header")
periksa(int.from_bytes(mentah[16:18], "big") == 4096, "ukuran halaman")
periksa(len(mentah) % 4096 == 0, "panjang kelipatan halaman")

with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
    f.write(mentah)
    path = f.name
try:
    con = sqlite3.connect(path)
    ic = con.execute("PRAGMA integrity_check").fetchone()[0]
    periksa(ic == "ok", f"integrity_check: {ic}")
    baris = con.execute(
        "SELECT rowid, nama, umur FROM orang ORDER BY rowid").fetchall()
    periksa(baris == [
        (1, "Andi", 30),
        (2, "Budi", None),
        (3, "Citra", 25),
        (4, "Dewi Lestari — é", -7),
        (5, b"\x00\x01blob", 9999999999),
    ], f"isi sqlite3: {baris}")
    con.close()
finally:
    os.unlink(path)

baca = BasisData(mentah)
periksa(baca.daftar_tabel() == ["orang"], "daftar tabel pembaca")
baris30 = baca.baca_tabel("orang")
periksa([b["_rowid_"] for b in baris30] == [1, 2, 3, 4, 5],
        "rowid pembaca")
periksa(baris30[1]["nama"] == "Budi" and baris30[1]["umur"] is None,
        "NULL pembaca")
periksa(baris30[3]["nama"] == "Dewi Lestari — é", "unicode pembaca")

print(f"IRISAN 1 LULUS: {cek} cek")
