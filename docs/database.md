# Model relasi akademik

```mermaid
erDiagram
    AcademicYear ||--o{ Semester : periode
    Semester ||--o| AssessmentPolicy : aturan
    AcademicYear ||--o{ Classroom : rombel
    Teacher o|--o{ Classroom : wali
    AcademicYear ||--o{ Enrollment : tahun
    Classroom ||--o{ Enrollment : anggota
    Student ||--o{ Enrollment : riwayat
    Classroom ||--o{ Course : kelas
    Subject ||--o{ Course : pelajaran
    Teacher ||--o{ Course : pengampu
    Semester ||--o{ Course : pelaksanaan
    Course ||--|{ Schedule : pertemuan
    Schedule ||--o{ Attendance : sesi
    Enrollment ||--o{ Attendance : presensi
    Enrollment ||--o{ Grade : hasil
    Course ||--o{ Grade : penilaian
    Teacher o|--o| User : mengajar
    Student o|--o{ User : akses_pribadi_atau_wali
    User o|--o{ Activity : pelaku
```

- PK adalah `BigAutoField` dari Django. FK akademik memakai `PROTECT` agar penghapusan data master tidak menghilangkan riwayat. ID pelaku pada audit boleh menjadi `NULL` saat akun dihapus. Nama tabel memakai prefiks `academy_` dan `accounts_`. Tabel sesi dan autentikasi bawaan Django dikelola juga oleh migrasi.
- `User.role` memiliki tiga nilai tetap, dibatasi aplikasi dan *check constraint*: `admin` tanpa tautan, `teacher` wajib tepat satu guru, `student` wajib tepat satu siswa. Satu siswa dapat ditautkan ke beberapa akun (misalnya orang tua dan siswa sendiri); administrator memverifikasi hubungan di luar aplikasi sebelum menautkan. Belum ada akses lintas anak dalam satu akun.
- Keanggotaan siswa berlaku per tahun ajaran. `Enrollment.year` diturunkan dari kelas untuk indeks unik `(student, year)`. Perpindahan lintas tahun membuat keanggotaan baru. Keanggotaan yang memiliki nilai/presensi tidak boleh dipindahkan. Tahun kelas atau semester yang sudah dirujuk juga tidak boleh diganti.
- Satu semester aktif global, periode lain dapat dipilih untuk melihat/mengelola arsip. Satu `Course` adalah satu tanggung jawab kelas–mapel–semester; beberapa slot jadwal menggunakan relasi yang sama. Satu penanggung jawab nilai per mapel di kelas tersebut. Benturan kelas/guru diuji sebagai interval waktu setengah terbuka pada hari dan semester yang sama, di dalam transaksi dengan kunci semester.
- Unik `(schedule, enrollment, date)` mencegah dua catatan kehadiran per sesi. Hari dan rentang tanggal harus sesuai jadwal/semester, bukan tanggal mendatang. Unik `(course, enrollment)` mencegah nilai ganda. Relasi anggota dan kelas diverifikasi di sisi server.
- Tiga komponen nilai dapat diisi bertahap (0–100, dua desimal). Nilai akhir dan predikat diturunkan, bukan disalin. Tanpa kebijakan semester atau komponen lengkap, keduanya kosong. Bobot persen bilangan bulat berjumlah 100, ambang A > B > C dan D di bawah C ditetapkan administrator. Perhitungan dengan Decimal, pembulatan half-up dua desimal. Perubahan kebijakan menghitung ulang tampilan seluruh rapor semester tersebut.
- Operasi lintas baris (pergantian semester, pendaftaran siswa, jadwal, presensi, nilai) menggunakan transaksi. PostgreSQL mengunci baris yang menjadi induk operasi; transaksi tulis SQLite lokal memakai IMMEDIATE. Audit mencatat waktu, jenis perubahan, modul dan referensi, bukan isi nilai, kata sandi, atau kontak.

Asumsi operasional yang perlu disahkan sekolah sebelum penggunaan: satu kelas per siswa per tahun, satu pengampu penilaian per mapel dan rombel per semester, rentang 0–100 dan predikat A–D, serta akses baca nilai parsial oleh siswa/wali. Tidak ada kebijakan nilai atau kalender bawaan untuk sekolah.

## Kamus data ringkas

| Tabel | Data utama dan aturan |
| --- | --- |
| `accounts_user` | Model pengguna kustom Django: username, email opsional, hash sandi, status, role, `teacher_id` atau `student_id`. Username dan email nonkosong unik tanpa membedakan kapital. Peran ini menjadi sumber otorisasi aplikasi, bukan `is_staff`. |
| `academy_academicyear` | Nama tahun ajaran unik. |
| `academy_semester` | `year_id`, nama unik dalam tahun, `start`, `end`, `active`; awal ≤ akhir, periode kalender tidak tumpang tindih. |
| `academy_assessmentpolicy` | `semester_id` unik, `task`, `midterm`, `exam` adalah persen; `a`, `b`, `c` adalah ambang predikat. |
| `academy_student` | NIS/ID unik, nama, gender, tanggal lahir opsional, alamat, aktif. |
| `academy_teacher` | NIP/ID opsional unik bila diisi, nama, gender, alamat, telepon, aktif. |
| `academy_classroom` | Nama unik per `year_id`, tingkat, `homeroom_id` opsional ke guru. |
| `academy_enrollment` | Penempatan `student_id` di `classroom_id` per `year_id`. Nilai/presensi mengacu ke penempatan, bukan kelas saat ini. |
| `academy_subject` | Kode unik, nama, keterangan. |
| `academy_course` | Relasi pembelajaran dengan `classroom_id`, `subject_id`, `semester_id`, `teacher_id`; dibuat bersama jadwal. |
| `academy_schedule` | `course_id`, nomor hari ISO (1 Senin s.d. 7 Minggu), `start`, `end` berupa jam lokal. |
| `academy_attendance` | `enrollment_id`, `schedule_id`, `date`, `status` (`H`, `S`, `I`, `A`), waktu pembaruan. |
| `academy_grade` | `course_id`, `enrollment_id`, `task`, `midterm`, `exam` desimal nullable. Minimal satu komponen per baris. Waktu pembaruan, tanpa kolom nilai akhir tersalin. |
| `academy_activity` | `actor_id`, ringkasan, referensi tipe objek dan PK, waktu. Bukan salinan penuh data atau riwayat versi nilai. |
| `django_session` | Sesi pengguna di database; cookie browser hanya membawa pengenal sesi. |

## Migrasi dan konsistensi

- Django membuat model akademik awal, kemudian model akun dan FK yang saling bergantung (`academy.0001_initial`, `accounts.0001_initial`, `academy.0002_initial`). Gunakan `python manage.py showmigrations`, `python manage.py migrate --plan` dan `python manage.py migrate` pada lingkungan yang dituju. Jangan mengedit tabel atau migrasi yang sudah diterapkan secara manual.
- Pada perubahan skema, buat migrasi baru, tinjau SQL dengan `python manage.py sqlmigrate NAMA_APLIKASI NOMOR`, uji dari basis data kosong dan dari versi sebelumnya, lakukan backup, baru migrasi produksi. Seed tidak berjalan sebagai bagian dari `migrate`.
- PK, FK, indeks unik, pilihan peran, rentang nilai, total bobot, urutan waktu dan batas predikat ditegakkan di database. Pemeriksaan lintas tabel (kelas harus sesuai tahun, pengampu, tanggal pertemuan, larangan memindahkan riwayat, benturan waktu) dilakukan oleh form/layanan dalam transaksi. Gunakan jalur aplikasi tersebut untuk penulisan; `bulk_create` atau SQL dari luar aplikasi tidak menjalankan validasi model Django.
- `academy/access.py` memusatkan pembatasan hasil. Penyimpanan presensi dan nilai memeriksa ulang penugasan dan daftar siswa pada saat transaksi. Nilai/presensi menggunakan upsert dengan kunci unik. Penanda versi dari waktu pembaruan mencegah penimpaan formulir kelas yang sudah kedaluwarsa. Perubahan beserta aktivitas disimpan dalam transaksi yang sama.
- Langkah backup, latihan pemulihan dan pengelolaan akses ada di [panduan operasional](operasional.md).
