# SIAKAD CLC SMPT Nabawan

Aplikasi web akademik untuk Community Learning Center SMPT Nabawan, Sabah, Malaysia. Repositori **NabawanTroops**. Antarmuka berbahasa Indonesia, zona waktu `Asia/Kuching` (UTC+8).

| Peran | Alur utama |
| --- | --- |
| Administrator | Data master, tahun dan semester, wali kelas, akun, jadwal, presensi, nilai, pengaturan nilai, rapor |
| Guru | Jadwal pribadi, kelas yang diampu, presensi dan nilai untuk pelajaran yang ditugaskan |
| Siswa / wali | Profil, jadwal kelas, riwayat presensi, nilai, rapor pribadi, cetak dan PDF |

Halaman internal memerlukan sesi. Pemeriksaan peran dan relasi dilakukan di server, termasuk saat mengambil PDF. Tidak ada registrasi publik. **Tidak ada akun atau bobot penilaian bawaan di mode operasional.**

## 1. Instalasi

Gunakan Python 3.11 atau 3.12 dengan `venv` dan `pip`. Instalasi biasa tidak memerlukan Node.js, CDN, layanan email, atau proses build frontend. Jalankan dari akar repositori.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env     # hanya pada instalasi baru; jangan timpa konfigurasi lama
python manage.py check
```

Di Windows gunakan `py -m venv .venv`, `.venv\Scripts\Activate.ps1`, dan `Copy-Item .env.example .env` di PowerShell. Jika ada beberapa versi Python, gunakan `python3.11` atau `python3.12` saat membuat lingkungan.

## 2. Pilih cara menjalankan

### Mencoba demo

```sh
./scripts/demo.sh
```

Skrip menjalankan migrasi, mengisi contoh di database terpisah, lalu melayani aplikasi di port `8000`. Buka `http://127.0.0.1:8000/`, pilih **Admin**, **Guru**, atau **Siswa** pada bagian **Akses cepat demo**. Gunakan **Keluar** untuk berganti peran. Port lain: `PORT=8001 ./scripts/demo.sh`.

Di panel **Live Preview** Arena, pilih peran langsung di bawah **Selamat datang!**. Tidak perlu memasukkan kata sandi atau membuka tab baru. Sesi panel bersifat sementara: jika memuat ulang panel, pilih peran lagi.

Di PowerShell, atau untuk menjalankan langkah satu per satu:

```powershell
$env:DJANGO_ENV = 'demo'
python manage.py migrate
python manage.py seed_demo
python manage.py runserver 0.0.0.0:8000
# Setelah menghentikan server dengan Ctrl+C:
Remove-Item Env:DJANGO_ENV
```

`demo` hanya memakai `var/demo.sqlite3`, mengabaikan `DATABASE_URL`. Seed berisi nama, kalender, kebijakan, jadwal dan hasil **fiktif**. Perintah dapat diulang tanpa menduplikasi data, dan menolak mode lain. Perubahan tersimpan dan terlihat oleh pengguna demo lain. Jangan masukkan data pribadi, apalagi kata sandi sungguhan. Akses cepat tidak menggunakan kata sandi umum dan rutenya tidak didaftarkan di luar demo. Jangan mengekspos demo ke jaringan tak tepercaya.

### Instalasi lokal kosong

Pastikan `DJANGO_ENV=local`, `DATABASE_URL` kosong dan tidak ada variabel shell yang menimpanya. Hentikan server demo lebih dulu bila menggunakan port yang sama.

```sh
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:8000
```

Masuk melalui `http://127.0.0.1:8000/` memakai username atau email dan kata sandi yang baru dibuat. Akun pertama otomatis berperan **Administrator**. Isi tahun ajaran, semester, master, jadwal, lalu aturan nilai sesuai [panduan penggunaan](docs/penggunaan.md). SQLite lokal ada di `var/local.sqlite3`. Gunakan `python manage.py changepassword USERNAME` di konsol tepercaya untuk pemulihan administrator utama. Perintah meminta kata sandi secara interaktif.

### Produksi

Gunakan `DJANGO_ENV=production`, PostgreSQL, domain sendiri, HTTPS, dan kunci acak dari pengelola rahasia. Jangan gunakan `runserver` atau akses cepat. Ikuti [deployment, keamanan dan backup](docs/operasional.md). Konfigurasi shell didahulukan atas `.env`. Folder `var/`, `staticfiles/`, `.env` dan salinan database tidak boleh masuk Git.

## 3. Verifikasi

```sh
python -m pip install -r requirements-dev.txt
python manage.py test
python manage.py makemigrations --check
ruff check .
# Pengujian browser eksplisit, terpisah dari tes backend:
python -m playwright install chromium
python manage.py test qa.browser
```

Lihat [cakupan uji dan pemeriksaan manual](docs/pengujian.md). Gunakan lingkungan uji, bukan database produksi.

## 4. Arsitektur dan dokumentasi

Django 5.2 LTS merender HTML di server. Form dan navigasi memakai URL relatif, dengan JavaScript untuk interaksi lokal. Tidak ada layanan API terpisah yang perlu dijalankan. Data ditulis oleh Django ORM; PDF A4 dibuat di memori oleh ReportLab, tanpa mengunggah data ke penyedia lain.

| Lokasi | Tanggung jawab |
| --- | --- |
| `config/` | Pengaturan lingkungan, sesi, header, rute, WSGI/ASGI, halaman galat |
| `accounts/` | Pengguna, autentikasi username/email, pembatasan peran, profil, penggantian kata sandi |
| `academy/models.py`, `*/migrations/` | Model, FK, aturan integritas, migrasi versi |
| `academy/access.py` | Cakupan data per pengguna, periode, kelas dan penugasan |
| `academy/master.py`, `forms.py`, `lists.py`, `views.py`, `scheduling.py` | CRUD, validasi, pencarian, halaman kelas dan konflik jadwal |
| `academy/records.py`, `attendance.py`, `grades.py` | Transaksi catatan kelas, kebijakan nilai, presensi, riwayat, audit |
| `academy/dashboard.py`, `reports.py`, `pdf.py` | Ringkasan dari database, konteks rapor, ekspor PDF |
| `templates/`, `static/` | Layout, komponen, HTML, CSS, JS, ikon dan ilustrasi lokal |
| `academy/management/commands/seed_demo.py` | Data sintetis di luar database operasional |
| `academy/tests/`, `accounts/tests.py`, `qa/browser.py` | Tes aplikasi dan alur browser |

- [ERD, relasi dan asumsi sekolah](docs/database.md)
- [Petunjuk operator, guru dan wali](docs/penggunaan.md)
- [Deployment dan pemulihan data](docs/operasional.md)
- [Pengujian](docs/pengujian.md)

Inter dan ikon Lucide disertakan bersama lisensinya di `static/fonts/` dan `static/img/`. Ikon topi wisuda adalah penanda aplikasi umum, bukan lambang resmi institusi. Ilustrasi lanskap dan buku dibuat untuk antarmuka; keduanya bukan foto atau representasi fasilitas sekolah. PDF memakai font Vera yang didistribusikan bersama ReportLab.
