# Database

- Mesin: **SQLite** (file `${APPDATA_DIR}/backend/cctv.db`, mode WAL). Untuk 4
  kamera dan beberapa pengguna, SQLite lebih ringan dan lebih sedikit titik
  gagal daripada server database terpisah, karena itu tidak ada container DB.
  Skema ditulis dengan SQL standar agar bisa dipindah ke PostgreSQL bila kelak
  dibutuhkan.
- Rekaman & event deteksi diindeks oleh Frigate di database miliknya sendiri
  (`${APPDATA_DIR}/frigate/frigate.db`); database aplikasi tidak menduplikasinya.

## Migrasi

`migrations/NNNN_nama.sql` dijalankan otomatis oleh backend saat start, urut
nomor, sekali per file (dicatat di `schema_migrations`). Aturan:

1. Jangan mengubah file migrasi yang sudah dirilis; buat file baru.
2. Migrasi tidak boleh menghapus data kamera/pengguna.
3. Sebelum migrasi baru diterapkan pada database berisi data, backend
   membuat salinan `pre-migration-<waktu>.db` di folder yang sama.
4. Satu migrasi = satu transaksi: gagal → database tidak berubah, backend
   berhenti dengan pesan error (container restart dan mencoba lagi).

Backup/restore konfigurasi: lihat `scripts/backup.sh` dan `scripts/restore.sh`.
