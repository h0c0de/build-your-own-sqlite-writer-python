# Build Your Own Penulis Berkas SQLite (Python)

Pasangan penulis dari build 30 (pembaca): menulis basis
data SQLite BARU dari nol — header 100 byte, b-tree
tabel & indeks multi-level, record & tipe serial, dan
halaman overflow — yang dibaca balik dengan sempurna
oleh sqlite3 asli dan oleh pembaca build 30.

## Cara menjalankan uji

```
python3 uji_irisan1.py   # dasar: satu tabel, sqlite3 + pembaca 30
python3 uji_irisan2.py   # 5.000 baris, indeks terpakai, IPK, kosong
python3 uji_irisan3.py   # overflow + diferensial acak tiga arah
```

## Isi

- `penulisku.py` — penulisnya: `BasisDataBaru`
  (`buat_tabel`, `sisip`, `buat_indeks`, `render`,
  `simpan`), enkode record & varint, bulk-load b-tree
  terurut, rantai overflow.
- `sqliteku.py` — pembaca build 30, di-vendor apa
  adanya sebagai wasit kedua.
- `uji_irisan1.py` — header, magic, isi cocok di
  sqlite3 dan pembaca 30.
- `uji_irisan2.py` — interior multi-level, indeks yang
  benar-benar dipakai EXPLAIN QUERY PLAN, INTEGER
  PRIMARY KEY (NULL tersimpan, nilai = rowid), tabel
  kosong.
- `uji_irisan3.py` — baris 11 KB di halaman 1024
  (overflow), lalu dataset acak di 3 ukuran halaman:
  sqlite3, pembaca 30, dan isi logis harus sama.

## Hasil

**34 cek, semua lulus** — termasuk `PRAGMA
integrity_check` = ok di semua basis data uji.

## Catatan

Lingkup: tabel rowid + indeks kolom ASC kolasi BINARY,
enkoding UTF-8, skema yang muat satu halaman. Bukan
alat UPDATE/DELETE — penulis satu arah ala dump/restore.
