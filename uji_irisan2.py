"""Irisan 2: skala + indeks + INTEGER PRIMARY KEY."""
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


acak = random.Random(42)
db = BasisDataBaru(1024)
db.buat_tabel("besar", "CREATE TABLE besar (isi TEXT, angka INTEGER)")
rowid_besar = list(range(1, 5001))
acak.shuffle(rowid_besar)
for r in rowid_besar:
    db.sisip("besar", r * 2, (f"baris-{r}", r % 977 - 488))

db.buat_tabel("produk",
              "CREATE TABLE produk (kategori TEXT, harga INTEGER, "
              "nama TEXT)")
kategori = ["makan", "minum", "alat", "buku"]
for i in range(1, 2001):
    db.sisip("produk", i, (kategori[i % 4], (i * 37) % 5000,
                           f"produk-{i}"))
db.buat_indeks("idx_produk", "produk",
               "CREATE INDEX idx_produk ON produk (kategori, harga)",
               [0, 1])
db.buat_tabel("akun",
              "CREATE TABLE akun (id INTEGER PRIMARY KEY, nama TEXT)")
db.sisip("akun", 10, (None, "sepuluh"))
db.sisip("akun", 3, (None, "tiga"))
db.buat_tabel("kosong", "CREATE TABLE kosong (x TEXT)")

mentah = db.render()
with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
    f.write(mentah)
    path = f.name
try:
    con = sqlite3.connect(path)
    ic = con.execute("PRAGMA integrity_check").fetchone()[0]
    periksa(ic == "ok", f"integrity_check: {ic}")
    periksa(con.execute("SELECT COUNT(*) FROM besar").fetchone()[0]
            == 5000, "jumlah baris besar")
    contoh = con.execute(
        "SELECT isi, angka FROM besar WHERE rowid = 2468").fetchone()
    periksa(contoh == ("baris-1234", 1234 % 977 - 488),
            f"baris tengah: {contoh}")
    jumlah = con.execute(
        "SELECT SUM(angka) FROM besar").fetchone()[0]
    periksa(jumlah == sum(r % 977 - 488 for r in range(1, 5001)),
            "SUM besar")
    # indeks benar-benar dipakai
    plan = con.execute(
        "EXPLAIN QUERY PLAN SELECT nama FROM produk "
        "WHERE kategori = 'alat' AND harga > 4000").fetchall()
    teks_plan = " ".join(str(p) for p in plan)
    periksa("USING INDEX idx_produk" in teks_plan
            or "USING COVERING INDEX idx_produk" in teks_plan,
            f"rencana query: {teks_plan}")
    hasil_idx = con.execute(
        "SELECT rowid, harga FROM produk WHERE kategori = 'alat' "
        "AND harga > 4000 ORDER BY harga").fetchall()
    harapan = sorted(
        ((i, (i * 37) % 5000) for i in range(1, 2001)
         if kategori[i % 4] == "alat" and (i * 37) % 5000 > 4000),
        key=lambda t: t[1])
    periksa(hasil_idx == harapan, "hasil query indeks")
    periksa(con.execute(
        "SELECT id, nama FROM akun ORDER BY id").fetchall()
        == [(3, "tiga"), (10, "sepuluh")], "INTEGER PRIMARY KEY")
    periksa(con.execute("SELECT COUNT(*) FROM kosong").fetchone()[0]
            == 0, "tabel kosong")
    con.close()
finally:
    os.unlink(path)

baca = BasisData(mentah)
periksa(sorted(baca.daftar_tabel()) == ["akun", "besar", "kosong",
                                        "produk"],
        "daftar tabel pembaca")
periksa(len(baca.baca_tabel("besar")) == 5000, "pembaca: besar penuh")
satu = baca.cari_rowid("besar", 2468)
periksa(satu is not None and satu["isi"] == "baris-1234",
        "pembaca cari_rowid")

print(f"IRISAN 2 LULUS: {cek} cek")
