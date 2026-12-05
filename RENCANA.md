# Rencana Build 60 — Penulis Berkas SQLite

Panduan: dokumentasi format berkas SQLite (sqlite.org/
fileformat2.html, domain publik). Wasit: stdlib sqlite3
asli (membaca balik + PRAGMA integrity_check) dan
pembaca build 30 (sqliteku.py, di-vendor apa adanya).

Lingkup: menulis basis data baru dari nol — header
100 byte, b-tree tabel (daun/interior, multi-level),
b-tree indeks, record & tipe serial, halaman overflow
untuk muatan besar, skema di sqlite_master. Operasi:
buat tabel, sisip baris (bulk-load terurut), buat
indeks. Di luar lingkup (dinyatakan): UPDATE/DELETE,
tabel WITHOUT ROWID, skema yang tidak muat satu
halaman, enkoding selain UTF-8.

## Irisan

1. **Tulis dasar** — header, satu tabel, halaman daun.
   Uji: sqlite3 membuka, SELECT cocok, integrity_check
   ok, pembaca build 30 membaca isi yang sama.
2. **Skala + indeks** — ribuan baris (interior
   multi-level), banyak tabel, indeks yang benar-benar
   dipakai query (EXPLAIN QUERY PLAN), tipe campuran
   (NULL/int negatif/float/blob/teks unicode), rowid
   loncat & sisip tak berurutan.
3. **Overflow + diferensial acak** — baris raksasa
   (muatan > halaman, halaman 1024), lalu dataset acak
   berseed: tulis dgn penulis ini, baca dgn sqlite3
   DAN pembaca build 30; bandingkan isi logis dgn basis
   data yg ditulis sqlite3 sendiri.

## Pagar selesai

- [x] Irisan 1 lulus uji
- [x] Irisan 2 lulus uji
- [x] Irisan 3 lulus uji
- [x] README + CATATAN lengkap
- [x] Total 34 cek, semua lulus
