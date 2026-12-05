"""Penulis berkas SQLite dari nol (build 60).

Menulis basis data BARU yang valid: header 100 byte,
b-tree tabel & indeks (bulk-load terurut, multi-level),
record + tipe serial, dan halaman overflow. Wasitnya
sqlite3 asli dan pembaca build 30 (sqliteku.py).

Lingkup: tabel rowid + indeks (kolom ASC, kolasi
BINARY). Bukan untuk UPDATE/DELETE — ini penulis
satu arah, seperti dump/restore.
"""
import struct


def tulis_varint(n):
    """Varint SQLite: 7-bit big-endian; bentuk 9 byte
    memakai 8 byte pertama utk 56 bit atas + byte
    terakhir utk 8 bit bawah."""
    if n < 0:
        n += 1 << 64
    if n < (1 << 56):
        kelompok = []
        sisa = n
        while True:
            kelompok.append(sisa & 0x7F)
            sisa >>= 7
            if not sisa:
                break
        kelompok.reverse()
        return bytes([b | 0x80 for b in kelompok[:-1]]) \
            + bytes([kelompok[-1]])
    bawah = n & 0xFF
    atas = n >> 8
    kelompok = []
    for _ in range(8):
        kelompok.append(atas & 0x7F)
        atas >>= 7
    kelompok.reverse()
    return bytes([b | 0x80 for b in kelompok]) + bytes([bawah])


def _tipe_dan_isi(nilai):
    """-> (tipe serial, byte isi) utk satu nilai."""
    if nilai is None:
        return 0, b""
    if isinstance(nilai, bool):
        return (9 if nilai else 8), b""
    if isinstance(nilai, int):
        if nilai == 0:
            return 8, b""
        if nilai == 1:
            return 9, b""
        for tipe, ukuran in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 6),
                             (6, 8)):
            if -(1 << (8 * ukuran - 1)) <= nilai \
                    < (1 << (8 * ukuran - 1)):
                return tipe, nilai.to_bytes(ukuran, "big", signed=True)
        raise ValueError("int di luar 64-bit")
    if isinstance(nilai, float):
        return 7, struct.pack(">d", nilai)
    if isinstance(nilai, str):
        mentah = nilai.encode("utf-8")
        return 13 + 2 * len(mentah), mentah
    if isinstance(nilai, (bytes, bytearray)):
        mentah = bytes(nilai)
        return 12 + 2 * len(mentah), mentah
    raise TypeError(f"tipe tak didukung: {type(nilai)}")


def enkode_record(nilai_tuple):
    varint_tipe = b""
    isi = b""
    for v in nilai_tuple:
        tipe, mentah = _tipe_dan_isi(v)
        varint_tipe += tulis_varint(tipe)
        isi += mentah
    pj = len(varint_tipe) + 1
    while len(tulis_varint(pj)) + len(varint_tipe) != pj:
        pj = len(tulis_varint(pj)) + len(varint_tipe)
    return tulis_varint(pj) + varint_tipe + isi


def _peringkat(nilai):
    """Urutan tipe SQLite: NULL < angka < teks < blob."""
    if nilai is None:
        return 0
    if isinstance(nilai, (int, float)):
        return 1
    if isinstance(nilai, str):
        return 2
    return 3


def banding_nilai(a, b):
    """Perbandingan satu nilai ala SQLite (kolasi BINARY)."""
    pa, pb = _peringkat(a), _peringkat(b)
    if pa != pb:
        return -1 if pa < pb else 1
    if pa == 0:
        return 0
    if pa == 1:
        return (a > b) - (a < b)
    if pa == 2:
        a, b = a.encode("utf-8"), b.encode("utf-8")
    return (a > b) - (a < b)


def banding_kunci(a, b):
    """Bandingkan dua tuple kunci elemen demi elemen."""
    for x, y in zip(a, b):
        c = banding_nilai(x, y)
        if c:
            return c
    return (len(a) > len(b)) - (len(a) < len(b))


class _KunciUrut:
    __slots__ = ("kunci",)

    def __init__(self, kunci):
        self.kunci = kunci

    def __lt__(self, lain):
        return banding_kunci(self.kunci, lain.kunci) < 0


class _Alokator:
    def __init__(self):
        self.halaman = {}
        self.berikutnya = 2  # halaman 1 dicadangkan utk skema

    def ambil(self):
        n = self.berikutnya
        self.berikutnya += 1
        return n


class BasisDataBaru:
    def __init__(self, ukuran_halaman=4096):
        assert ukuran_halaman in (512, 1024, 2048, 4096, 8192,
                                  16384, 32768, 65536)
        self.ukuran = ukuran_halaman
        self.tabel = {}   # nama -> {"sql": str, "baris": {rowid: tuple}}
        self.indeks = {}  # nama -> {"tabel":, "sql":, "kolom": [int]}
        self.urutan = []  # ("tabel"/"indeks", nama) urut buat

    def buat_tabel(self, nama, sql):
        self.tabel[nama] = {"sql": sql, "baris": {}}
        self.urutan.append(("tabel", nama))

    def buat_indeks(self, nama, nama_tabel, sql, kolom):
        self.indeks[nama] = {"tabel": nama_tabel, "sql": sql,
                             "kolom": list(kolom)}
        self.urutan.append(("indeks", nama))

    def sisip(self, nama_tabel, rowid, nilai):
        self.tabel[nama_tabel]["baris"][rowid] = tuple(nilai)

    # ---------- potongan halaman ----------
    def _render_halaman(self, tipe, sel_list, awal=0, kanan=None):
        """sel_list: daftar byte sel -> byte satu halaman.
        kanan: penunjuk anak paling kanan (halaman interior)."""
        ukuran = self.ukuran
        hal = bytearray(ukuran)
        hal[awal] = tipe
        awal_isi = ukuran - sum(len(s) for s in sel_list)
        hal[awal + 3:awal + 5] = len(sel_list).to_bytes(2, "big")
        hal[awal + 5:awal + 7] = (awal_isi % 65536).to_bytes(2, "big")
        besar_kepala = 8
        if kanan is not None:
            hal[awal + 8:awal + 12] = kanan.to_bytes(4, "big")
            besar_kepala = 12
        pos = ukuran
        for i, sel in enumerate(sel_list):
            pos -= len(sel)
            hal[pos:pos + len(sel)] = sel
            hal[awal + besar_kepala + 2 * i:
                awal + besar_kepala + 2 * i + 2] = \
                (pos % 65536).to_bytes(2, "big")
        return bytes(hal)

    def _muat_overflow(self, alok, sisa):
        """Tulis rantai halaman overflow -> nomor halaman pertama."""
        per = self.ukuran - 4
        potongan = [sisa[i:i + per] for i in range(0, len(sisa), per)]
        nomor_list = [alok.ambil() for _ in potongan]
        for idx, (nomor, potong) in enumerate(zip(nomor_list, potongan)):
            berikut = nomor_list[idx + 1] if idx + 1 < len(nomor_list) \
                else 0
            hal = bytearray(self.ukuran)
            hal[0:4] = berikut.to_bytes(4, "big")
            hal[4:4 + len(potong)] = potong
            alok.halaman[nomor] = bytes(hal)
        return nomor_list[0]

    def _bagi_sel(self, alok, muatan, indeks=False):
        """-> (byte muatan yg tinggal di sel, halaman overflow/None).
        Rumus ambang persis dokumen format berkas."""
        U = self.ukuran
        X = ((U - 12) * 64 // 255) - 23 if indeks else U - 35
        P = len(muatan)
        if P <= X:
            return muatan, None
        M = ((U - 12) * 32 // 255) - 23
        K = M + (P - M) % (U - 4)
        dalam = K if K <= X else M
        hal_pertama = self._muat_overflow(alok, muatan[dalam:])
        return muatan[:dalam], hal_pertama

    # ---------- interior generik ----------
    def _kemas_interior(self, alok, anak, tabel):
        """anak: [(nomor, kunci_maks)] -> satu tingkat interior:
        [(nomor halaman interior, kunci maks subtree)].
        Sel interior menunjuk semua anak kecuali yg terakhir
        di grupnya; yg terakhir jadi penunjuk kanan."""
        hasil = []
        i = 0
        while i < len(anak):
            sel = []
            terpakai = 12
            j = i
            while j < len(anak) - 1:
                nomor, kunci_maks = anak[j]
                if tabel:
                    s = nomor.to_bytes(4, "big") \
                        + tulis_varint(kunci_maks)
                else:
                    dalam, hal_over = self._bagi_sel(
                        alok, kunci_maks, indeks=True)
                    s = nomor.to_bytes(4, "big") \
                        + tulis_varint(len(kunci_maks)) + dalam
                    if hal_over is not None:
                        s += hal_over.to_bytes(4, "big")
                if terpakai + 2 + len(s) > self.ukuran and sel:
                    break
                sel.append(s)
                terpakai += 2 + len(s)
                j += 1
            kanan = anak[j][0]
            nomor_hal = alok.ambil()
            alok.halaman[nomor_hal] = self._render_halaman(
                0x05 if tabel else 0x02, sel, kanan=kanan)
            hasil.append((nomor_hal, anak[j][1]))
            i = j + 1
        return hasil

    def _naik_tingkat(self, alok, anak, tabel):
        tingkat = anak
        while len(tingkat) > 1:
            tingkat = self._kemas_interior(alok, tingkat, tabel)
        return tingkat[0][0]

    # ---------- b-tree tabel ----------
    def _bangun_tabel(self, alok, baris_terurut):
        """baris_terurut: [(rowid, record_bytes)] -> root page."""
        daun = []
        sel_kini = []
        terpakai = 8
        maks_kini = [0]

        def tutup_daun():
            nonlocal sel_kini, terpakai
            nomor = alok.ambil()
            alok.halaman[nomor] = self._render_halaman(0x0D, sel_kini)
            daun.append((nomor, maks_kini[0]))
            sel_kini = []
            terpakai = 8

        for rowid, record in baris_terurut:
            dalam, hal_over = self._bagi_sel(alok, record)
            sel = tulis_varint(len(record)) + tulis_varint(rowid) + dalam
            if hal_over is not None:
                sel += hal_over.to_bytes(4, "big")
            if terpakai + 2 + len(sel) > self.ukuran and sel_kini:
                tutup_daun()
            sel_kini.append(sel)
            maks_kini[0] = rowid
            terpakai += 2 + len(sel)
        if sel_kini or not daun:
            tutup_daun()
        return self._naik_tingkat(alok, daun, tabel=True)

    # ---------- b-tree indeks ----------
    def _kemas_level_indeks(self, alok, item):
        """item: [(halaman anak, record pemisah sesudahnya/None)]
        -> item tingkat di atasnya. Sel interior indeks memuat
        record pemisah SUNGGUHAN (entri indeks tinggal di
        tepat satu sel di seluruh pohon) — bukan salinan
        kunci maks anak seperti b-tree tabel."""
        hasil = []
        i = 0
        while i < len(item):
            sel = []
            terpakai = 12
            j = i
            while j < len(item):
                nomor, pemisah = item[j]
                if pemisah is None:
                    break  # anak terakhir global: wajib jadi kanan
                dalam, hal_over = self._bagi_sel(
                    alok, pemisah, indeks=True)
                s = nomor.to_bytes(4, "big") \
                    + tulis_varint(len(pemisah)) + dalam
                if hal_over is not None:
                    s += hal_over.to_bytes(4, "big")
                if terpakai + 2 + len(s) > self.ukuran and sel:
                    break
                sel.append(s)
                terpakai += 2 + len(s)
                j += 1
            kanan = item[j][0]
            nomor_hal = alok.ambil()
            alok.halaman[nomor_hal] = self._render_halaman(
                0x02, sel, kanan=kanan)
            hasil.append((nomor_hal, item[j][1]))
            i = j + 1
        return hasil

    def _bangun_indeks(self, alok, entri):
        """entri: [record_bytes] terurut menurut kunci -> root.
        Record yg meluber dari daun yg penuh NAIK menjadi
        pemisah di halaman interior (tidak tinggal di daun)."""
        item = []  # (halaman daun, record pemisah sesudahnya/None)
        sel_kini = []
        terpakai = 8
        for record in entri:
            dalam, hal_over = self._bagi_sel(alok, record, indeks=True)
            sel = tulis_varint(len(record)) + dalam
            if hal_over is not None:
                sel += hal_over.to_bytes(4, "big")
            if terpakai + 2 + len(sel) > self.ukuran and sel_kini:
                nomor = alok.ambil()
                alok.halaman[nomor] = self._render_halaman(0x0A, sel_kini)
                item.append((nomor, record))  # record naik sbg pemisah
                sel_kini = []
                terpakai = 8
                continue
            sel_kini.append(sel)
            terpakai += 2 + len(sel)
        nomor = alok.ambil()
        alok.halaman[nomor] = self._render_halaman(0x0A, sel_kini)
        item.append((nomor, None))
        while len(item) > 1:
            item = self._kemas_level_indeks(alok, item)
        return item[0][0]

    # ---------- render ----------
    def render(self):
        alok = _Alokator()
        akar = {}
        for jenis, nama in self.urutan:
            if jenis == "tabel":
                baris = self.tabel[nama]["baris"]
                sel = [(rowid, enkode_record(nilai))
                       for rowid, nilai in sorted(baris.items())]
                akar[nama] = self._bangun_tabel(alok, sel)
            else:
                info = self.indeks[nama]
                baris = self.tabel[info["tabel"]]["baris"]
                entri = []
                for rowid, nilai in baris.items():
                    kunci = tuple(nilai[i] for i in info["kolom"]) \
                        + (rowid,)
                    entri.append((kunci, enkode_record(kunci)))
                entri.sort(key=lambda e: _KunciUrut(e[0]))
                akar[nama] = self._bangun_indeks(
                    alok, [r for _k, r in entri])
        # skema (halaman 1)
        sel_skema = []
        rowid = 1
        for jenis, nama in self.urutan:
            if jenis == "tabel":
                info = self.tabel[nama]
                record = enkode_record(
                    ("table", nama, nama, akar[nama], info["sql"]))
            else:
                info = self.indeks[nama]
                record = enkode_record(
                    ("index", nama, info["tabel"], akar[nama],
                     info["sql"]))
            sel_skema.append(tulis_varint(len(record))
                             + tulis_varint(rowid) + record)
            rowid += 1
        total_sel = 100 + 8 + 2 * len(sel_skema) \
            + sum(len(s) for s in sel_skema)
        assert total_sel <= self.ukuran, \
            "skema tidak muat satu halaman (di luar lingkup)"
        hal1 = bytearray(self._render_halaman(0x0D, sel_skema, awal=100))
        total_halaman = alok.berikutnya - 1
        kepala = bytearray(100)
        kepala[0:16] = b"SQLite format 3\x00"
        kepala[16:18] = (1 if self.ukuran == 65536
                         else self.ukuran).to_bytes(2, "big")
        kepala[18] = 1
        kepala[19] = 1
        kepala[21] = 64
        kepala[22] = 32
        kepala[23] = 32
        kepala[24:28] = (1).to_bytes(4, "big")          # change counter
        kepala[28:32] = total_halaman.to_bytes(4, "big")
        kepala[40:44] = (1).to_bytes(4, "big")          # schema cookie
        kepala[44:48] = (4).to_bytes(4, "big")          # schema format
        kepala[56:60] = (1).to_bytes(4, "big")          # UTF-8
        kepala[92:96] = (1).to_bytes(4, "big")          # version-valid-for
        kepala[96:100] = (3051000).to_bytes(4, "big")   # versi SQLite
        hal1[0:100] = kepala
        alok.halaman[1] = bytes(hal1)
        out = bytearray()
        for nomor in range(1, total_halaman + 1):
            out += alok.halaman[nomor]
        return bytes(out)

    def simpan(self, path):
        with open(path, "wb") as f:
            f.write(self.render())
