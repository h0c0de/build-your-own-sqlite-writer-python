# Catatan Build 60 — Penulis Berkas SQLite

## Irisan 1 — Tulis dasar

Konsep inti: berkas SQLite adalah kumpulan halaman
berukuran tetap; halaman 1 berbagi ruang dengan header
100 byte, jadi b-tree skema mulai di offset 100 dan
semua penunjuk sel tetap dihitung dari awal halaman.

Temuan: tidak ada — sqlite3 dan pembaca build 30
langsung setuju pada lari pertama.

## Irisan 2 — Skala + indeks

Konsep inti: b-tree tabel dan b-tree indeks berbeda
sifat di halaman interiornya.

Temuan (bug paling berharga di build ini):
- Sel interior b-tree TABEL hanya memuat kunci rowid
  pembatas — salinan aman, karena kunci bukan data.
- Sel interior b-tree INDEKS memuat record data
  SUNGGUHAN: entri indeks tinggal di tepat satu sel di
  seluruh pohon. Versi pertama saya menyalin record
  terbesar daun ke sel interior sambil tetap
  menyimpannya di daun — hasil: scan indeks menghitung
  2.030 entri untuk 2.000 baris, dan integrity_check
  menjawab persis "wrong # of entries in index".
- Perbaikannya mengikuti cara SQLite menumbuhkan pohon:
  saat daun penuh, record berikutnya NAIK menjadi
  pemisah di interior (tidak masuk daun mana pun);
  di tingkat-tingkat atas, pemisah sesudah anak paling
  kanan sebuah halaman ditangguhkan ke tingkat di
  atasnya, dan maksimum global pohon tidak pernah
  dipromosikan — ia tetap tinggal di daun paling kanan.
- INTEGER PRIMARY KEY: record menyimpan NULL di posisi
  kolom itu; nilainya adalah rowid itu sendiri.

## Irisan 3 — Overflow + diferensial

Konsep inti: ambang muatan di dalam sel berbeda untuk
tabel (X = U-35) dan indeks (X = ((U-12)*64/255)-23),
dan sisa muatan dihitung dengan rumus M/K yang sama —
salah ambang, halaman dibaca sebagai korup.

Temuan: baris 11.200 byte di halaman 1024 (rantai
overflow ±12 halaman) dibaca utuh oleh sqlite3 dan
pembaca 30; dataset acak 400 baris × 3 ukuran halaman
identik di ketiga pembaca.
