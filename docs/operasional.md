# Operasional, deployment dan pemulihan

## Batas lingkungan

| Variabel | Fungsi |
| --- | --- |
| `DJANGO_ENV` | `local`: pengembangan kosong (SQLite atau `DATABASE_URL` uji). `demo`: selalu SQLite demonstrasi sendiri. `production`: mewajibkan PostgreSQL, domain dan kunci. |
| `DJANGO_SECRET_KEY` | Rahasia acak panjang dan unik per lingkungan. Minimal 50 karakter di produksi. Gunakan generator acak kriptografis dalam secret manager. Jangan gunakan nilai demo atau mengirimnya lewat chat, perintah yang tercatat, atau Git. Jika kosong di lokal/demo, berkas kunci acak dibuat di `var/`. |
| `DJANGO_DEBUG` | `0` secara bawaan. `1` hanya untuk debugging lokal. Dipaksa mati di produksi dan pratinjau publik. |
| `DJANGO_ALLOWED_HOSTS` | Daftar host dipisah koma, tanpa skema/path/port. Gunakan nama domain sekolah yang benar; jangan memakai wildcard. |
| `DATABASE_URL` | DSN dari penyedia PostgreSQL, diinjeksi sebagai rahasia. Gunakan koneksi privat atau TLS tervalidasi (`sslmode=verify-full` serta CA sesuai penyedia). Abaikan untuk SQLite bawaan. |
| `TRUST_PROXY_SSL` | `1` hanya jika proksi tepercaya menghapus header dari klien dan menetapkan `X-Forwarded-Proto` sendiri. Selain itu gunakan `0`. |
| `ARENA_PREVIEW` | Hanya berlaku pada `demo`. Mode `1` untuk pratinjau HTTPS di platform pengembangan. Panel tersemat menggunakan sesi sementara tanpa ketergantungan pada cookie atau pop-up. Jangan gunakan untuk situs sekolah. |

Aplikasi membaca `.env` di akar proyek, tanpa menimpa variabel lingkungan proses. Simpan rahasia di penyedia konfigurasi server. Jangan memberikan isi `.env`, folder `var/`, dump, log atau salinan rapor kepada pihak tak berwenang.

### Pratinjau tersemat (khusus demo)

Dalam panel, pilih langsung **Admin**, **Guru** atau **Siswa**. Sesi panel berdiri sendiri di cache proses (masa berlaku 30 menit, untuk satu proses pengembangan). Akses sementara hanya disimpan dalam memori dokumen, bukan di URL, cookie, atau penyimpanan browser. Muat ulang penuh atau tutup panel akan mengharuskan masuk kembali. Gunakan **Keluar** untuk mengakhiri sesi di server. Perubahan data demo tetap tersimpan di SQLite. Permintaan melalui panel tetap melewati validasi CSRF, autentikasi dan pembatasan data Django. Jalur khusus ini tidak didaftarkan pada instalasi lokal biasa atau produksi.

## Deployment dengan PostgreSQL dan Gunicorn

1. Siapkan peladen Linux/PaaS yang menjalankan proses Python WSGI jangka panjang, Python 3.11/3.12, PostgreSQL 14+ (diuji pada 17), domain serta sertifikat TLS. Pisahkan database, akun dan kunci untuk pengembangan, uji penerimaan, dan produksi. Gunakan skema yang hanya dapat diakses oleh aplikasi dan pengelola resmi. Jangan publikasikan tabel akademik sebagai API anonim.
2. Gunakan peran migrator untuk DDL. Beri peran runtime hak baca/tulis yang dibutuhkan pada tabel aplikasi dan sequence, tanpa hak membuat database atau superuser. Batasi jaringan database ke aplikasi/administrator. Atur konektivitas, enkripsi saat tersimpan, backup terkelola, dan lokasi penyimpanan data sesuai kebijakan sekolah.
3. Injeksi konfigurasi produksi di atas, termasuk ketika menjalankan command rilis. Aplikasi menolak mulai bila konfigurasi wajib tidak lengkap. `DJANGO_ENV=production` mengaktifkan cookie Secure dan redirect HTTPS. Proksi harus mempertahankan `Host` domain publik. Untuk terminasi TLS di proksi, set `TRUST_PROXY_SSL=1` dan pastikan port Gunicorn tidak dapat diakses langsung dari internet. Semua subdomain terkait harus mendukung HTTPS karena header HSTS menyertakan subdomain dan flag preload.
4. Instal dari versi repositori yang disetujui. Pakai virtual environment per rilis. Siapkan backup sebelum perubahan basis data. Jalankan dari direktori yang memuat `manage.py`:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py migrate --plan
python manage.py migrate --noinput
python manage.py collectstatic --noinput
```

5. Hanya saat instalasi kosong, jalankan `python manage.py createsuperuser` sekali pada konsol tepercaya. Verifikasi pemilik akun. **Jangan jalankan seed demo di produksi.** Simpan kredensial secara aman dan jangan memakai akun administrator bersama.
6. Jalankan dengan pengelola proses yang mendukung restart, log terbatas, dan shutdown teratur:

```sh
gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 2 --timeout 60
```

Jumlah worker merupakan titik awal untuk diuji sesuai memori dan koneksi database. WhiteNoise menyajikan aset statis dari `staticfiles/` dengan nama terhash. Jalankan `collectstatic` di setiap rilis. Gunakan `GET /masuk/` sebagai pemeriksaan HTTP. Permintaan anonim ke `/` justru harus dialihkan ke `/masuk/`. Jangan cache HTML, PDF atau respons sesi di CDN/proksi.

7. Pastikan layanan berada di HTTPS, cookie bekerja, CSS dan ikon termuat, akses cepat demo **tidak ada**, layar pertama tidak berisi data contoh, peran teruji dan backup bisa dipulihkan. Siapkan periode, bobot, ambang dan akun sesuai [panduan](penggunaan.md). Jalankan UAT menggunakan data fiktif terpisah lebih dahulu. Hindari pengujian pada data siswa asli.
8. Untuk rollback, hentikan penulisan. Jika perubahan skema kompatibel, kembalikan rilis aplikasi dan aset sebelumnya. Jika tidak, pulihkan cadangan sebelum migrasi ke database baru, verifikasi bersama petugas akademik lalu arahkan aplikasi versi yang sesuai ke database tersebut. Rekonsiliasi perubahan yang terjadi sesudah backup; jangan menimpa sumber sebelum pemulihan diverifikasi.

### Kontrol operasi

- Autentikasi memakai Argon2, sesi Django sisi server, cookie HttpOnly, CSRF pada POST, dan autentikasi wajib secara bawaan. Form HTML di-*escape*, query melalui ORM, dan kebijakan CSP membatasi sumber aset. Menu tidak menjadi pengganti otorisasi: setiap aksi cek peran serta tautan kelas atau siswa. Tidak ada akses publik ke file PDF yang disimpan di disk.
- Pembatas percobaan login bawaan bekerja per identitas per proses (enam kegagalan dalam lima menit). Untuk beberapa worker/replica, pasang pembatas tambahan terpusat di proksi atas permintaan login dan pantau kejadian penolakan. Pertimbangkan autentikasi tambahan di gerbang sekolah, terutama untuk administrator.
- Jalankan `python manage.py clearsessions` terjadwal, misalnya harian. Periksa akun, status guru dan relasi wali setiap pergantian tahun atau perubahan hak asuh. Cabut akses yang tidak berlaku. Hindari akun bersama. Terapkan penghapusan/retensi sesuai peraturan serta persetujuan institusi.
- Batasi akses log; jangan mencatat body, cookie, sandi, token, parameter pencarian identitas, atau isi rapor. `academy_activity` mencatat perubahan penting, bukan salinan seluruh baris. Gunakan pemantauan kegagalan aplikasi dan backup yang tidak memasukkan data siswa. Unduhan dan hasil cetak menjadi tanggung jawab penerima.

## Backup dan latihan pemulihan

Tetapkan jadwal, retensi, RPO/RTO, petugas dan persetujuan tertulis sebelum go-live. Sebagai titik awal, lakukan backup terenkripsi setiap hari dan sebelum migrasi; simpan salinan di lokasi terpisah dengan kontrol akses, uji pemulihan berkala. Untuk PostgreSQL terkelola, aktifkan snapshot dan pemulihan ke titik waktu sesuai kebutuhan. Jangan memasukkan data produksi ke repositori atau demo.

### PostgreSQL

Gunakan CLI PostgreSQL yang kompatibel. Atur `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, TLS dan kredensial melalui lingkungan aman/secret manager di host backup. `BACKUP_DIR` harus menunjuk volume cadangan terenkripsi terpisah. Jangan memasukkan URI berisi kata sandi sebagai argumen perintah.

```sh
set -eu
umask 077
: "${BACKUP_DIR:?Pilih lokasi backup privat}"
file="$BACKUP_DIR/siakad-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --format=custom --no-owner --no-acl --file="$file"
pg_restore --list "$file" >/dev/null
sha256sum "$file" > "$file.sha256"
```

Untuk latihan restore, siapkan **database tujuan kosong yang terisolasi** di host pemulihan. Periksa host dan nama dengan petugas kedua. Pastikan berkas berasal dari sumber tepercaya. Gunakan konfigurasi koneksi tujuan, bukan koneksi produksi.

```sh
sha256sum -c "$file.sha256"
: "${RESTORE_DB:?Pilih database tujuan kosong}"
pg_restore --exit-on-error --single-transaction --no-owner --no-acl --dbname="$RESTORE_DB" "$file"
```

Terapkan kembali hak akses peran yang tepat. Arahkan salinan aplikasi yang sesuai ke database hasil pemulihan, dengan rahasia terpisah. Periksa `showmigrations`, jumlah siswa/kelas, semester aktif, presensi sampel dan hasil rapor bersama operator resmi. Jangan kirim notifikasi ke pengguna dari lingkungan pemulihan. Sebelum cutover, akhiri sesi lama dan ikuti prosedur rotasi rahasia sekolah.

### SQLite lokal

Gunakan API backup SQLite agar snapshot konsisten. Contoh dari akar repositori di lingkungan lokal; tentukan `BACKUP_DIR` di luar repositori. Hanya untuk `var/local.sqlite3` (bukan PostgreSQL).

```sh
umask 077
python - <<'PY'
import os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
source = Path('var/local.sqlite3').resolve(strict=True)
target = Path(os.environ['BACKUP_DIR']) / datetime.now(timezone.utc).strftime('siakad-%Y%m%dT%H%M%SZ.sqlite3')
target.touch(mode=0o600, exist_ok=False)
with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as src, sqlite3.connect(target) as dst:
    src.backup(dst)
    assert dst.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not dst.execute('PRAGMA foreign_key_check').fetchall()
PY
```

Pulihkan dengan menghentikan aplikasi dan membuka salinan backup pada **instalasi lokal terpisah yang kosong**, sebagai `var/local.sqlite3`. Jangan mencampur berkas `-wal`/`-shm` dari database berbeda. Periksa integritas, migrasi, tampilan data dan akses sebelum melanjutkan operasi. Simpan salinan asli hingga hasil diterima.
