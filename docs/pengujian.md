# Verifikasi aplikasi

## Menjalankan ulang

Aktifkan `.venv` sesuai README dan gunakan `DJANGO_ENV=local` dengan `DATABASE_URL` kosong untuk SQLite. Jangan pernah menunjuk koneksi produksi. Django menyiapkan dan menghancurkan database pengujian terpisah. Gunakan `requirements-dev.txt` (termasuk `pypdf`, `ruff`, Playwright).

```sh
python -m pip install -r requirements-dev.txt
python -m pip check
python manage.py check
python manage.py makemigrations --check
ruff check .
ruff format --check .
python manage.py test -v 2
```

Ulangi perintah tes dengan `DATABASE_URL` PostgreSQL **uji** jika tersedia. Peran tes PostgreSQL harus dapat membuat dan membuang database tes, bukan peran runtime produksi. Untuk pengecekan rilis gunakan `python manage.py check --deploy` dan `python manage.py collectstatic --noinput` dengan konfigurasi produksi yang sah di lingkungan validasi.

### Browser

```sh
python -m playwright install chromium
python manage.py test qa.browser -v 2
```

Jika Chromium sudah disediakan lingkungan, isi `CHROMIUM_PATH` dengan lokasi executable. Instal pustaka pendukung browser sesuai OS jika belum ada. Pengujian memakai `StaticLiveServerTestCase`, bukan sesi pengguna atau server demo yang sedang aktif. Tes membuat kata sandi acak sementara dan membuka browser *headless*. Pengujian browser sengaja dipisahkan agar tes backend tetap dapat dijalankan tanpa Chromium.

## Cakupan yang dijalankan saat implementasi

| Kelompok | Verifikasi |
| --- | --- |
| Backend (24 kasus, SQLite dan PostgreSQL lokal 17) | Login username/email, hash, sesi, logout, perubahan sandi, profil, CSRF, penolakan akun nonaktif, akses anonim, proteksi peran, penautan ulang wali, input/escaping dan data kosong. |
| Master dan jadwal | Tambah, tampilkan, perbarui, hapus ketujuh master termasuk akun. Pergantian periode aktif, duplikasi, benturan waktu kelas/guru, jadwal berurutan, perlindungan data terpakai, penempatan lintas tahun dan isolasi jadwal. |
| Pembelajaran | Sesi dan tanggal tidak sah, penolakan siswa di luar kelas, penyimpanan serentak satu kelas, koreksi admin tanpa duplikasi, formulir kedaluwarsa, komponen parsial, nilai di luar rentang, bobot belum diatur, hitung ulang dan riwayat. |
| Rapor | Filter periode/penempatan, hak wali dan penolakan akses siswa lain, pelajaran tanpa nilai, tampilan HTML dan teks PDF yang dibaca kembali dengan `pypdf`. |
| Browser (2 skenario Chromium) | Navigasi dan CRUD melalui antarmuka; alur dari presensi dan nilai guru ke rapor siswa, unduh PDF, pemanggilan cetak dan render media cetak A4. Pemeriksaan lebar dokumen di 1440×900, 1280×720, 768×1024, 375×812. |

Pemeriksaan visual dan pemindaian aksesibilitas otomatis tambahan (axe-core, aturan WCAG 2 A/AA dan 2.1 AA) dilakukan pada halaman masuk, dashboard, daftar siswa, input presensi, nilai, akun, pengaturan nilai dan rapor, termasuk sejumlah tampilan seluler. Ini bukan sertifikasi aksesibilitas, pengujian semua kombinasi perangkat, penilaian keamanan eksternal atau pengujian beban produksi.

## Checklist penerimaan di sekolah

- [ ] Gunakan database UAT, bukan data asli. Verifikasi jadwal, zona waktu, pembagian kelas, kalender semester, rumus bobot dan batas predikat bersama pihak akademik.
- [ ] Administrator mencoba login dan keluar, pencarian, pagination, filter tahun dan periode, pembatalan/persetujuan penghapusan, unduhan, koreksi serta pembuatan akun dari awal.
- [ ] Guru mencoba memasukkan presensi dan nilai pada perangkat yang dipakai di kelas; simpan, muat ulang, ubah dan bandingkan hasil dengan perhitungan manual. Periksa halaman kosong saat semester baru.
- [ ] Wali mencoba akses satu siswa, melihat jadwal, presensi, nilai, rapor, mengunduh dan mencetak pada printer sebenarnya. Uji nama panjang dan aksara yang dipakai sekolah. Font PDF bawaan ditujukan untuk teks Latin.
- [ ] Periksa kontrol menggunakan Tab, Enter, panah dan Escape, pembesaran browser, pembaca layar, dan orientasi ponsel/tablet; uji pada peramban lain yang dipakai sekolah.
- [ ] Verifikasi HTTPS, kebijakan log, batas sesi, pergantian sandi, pencabutan akun, restore backup, retensi dan alur persetujuan data sebelum pengoperasian resmi.

### Regresi login Live Preview

```sh
DJANGO_ENV=demo ARENA_PREVIEW=1 PORT=8000 E2B_SANDBOX_ID=contoh-lokal python manage.py test qa.preview
```

Lima tes ini memeriksa login ketiga peran, pemisahan sesi mandiri dan sesi panel, pergantian akses saat masuk, penolakan POST tanpa CSRF atau dari origin lain, batas hak siswa, dan logout. Hanya database tes lokal yang digunakan.

Tes browser berikut menyimulasikan panel di dalam iframe HTTPS dengan proksi lokal yang tidak meneruskan cookie. Pop-up tidak diizinkan. Tes memeriksa tombol peran, login dan logout di panel yang sama, pencarian, navigasi kembali, pembaruan profil, penyimpanan presensi oleh guru, tampilan siswa, dan unduhan rapor PDF:

```sh
DJANGO_ENV=demo ARENA_PREVIEW=1 python manage.py test qa.panel
```
