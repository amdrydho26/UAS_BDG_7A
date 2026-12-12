# Backend GraphRAG — UAS Basis Data Graf

Backend Flask untuk Text2Cypher + Hybrid GraphRAG (Neo4j + Groq + Vector Index).

Untuk instalasi baru, siapkan Neo4j dan impor snapshot sesuai [panduan utama](../README.md). Bagian di bawah ini adalah referensi pengembangan.

## Menjalankan

Dari root proyek:

```bat
run.bat
```

Perintah tersebut menyiapkan dependency, membangun frontend React, menjalankan Flask dari `App/`, membuka `http://127.0.0.1:5067/`, dan menampilkan monitoring.

Mode development:

```bat
run-dev.bat
```

Monitoring standalone:

```bat
monitor.bat
```

Menghentikan sistem:

```bat
run.bat stop
```

## Konfigurasi

Salin `App/.env.example` ke `App/.env`, lalu isi konfigurasi lokal:

- `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`
- `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_REASONING_EFFORT`
- `APP_PORT` (default `5067`)

Endpoint API: `/api/health`, `/api/status`, `/api/schema`, `/api/neo4j-config`, `/api/ask`, `/api/ask_stream`.

Backend menyajikan build React dari `frontend/dist`. Jalankan `npm run build` di folder `frontend` bila ingin build manual.

Untuk pertanyaan jadwal langsung, backend mencari nama atau kode persis dulu, lalu memakai indeks full-text `matakuliahIndex` untuk mencari kandidat typo. Jika nama belum bisa dipastikan, chat menampilkan pilihan atau meminta nama lengkap. Jadwal dicari berdasarkan kode resmi tanpa Vector Search RPS. Pertanyaan lain tetap mengikuti alur GraphRAG.

- `kapan jadwal teknologi immersive` menampilkan jadwal untuk semua kelas yang tercatat. `immersive` juga dicari sebagai `imersif`.
- `kapan praktikum teknologi immersive` menampilkan sesi praktikum saja. Gunakan `jadwal teori ...` untuk sesi teori.
- `kapan jadwal teknolgi imersve kelas 7A` hanya menampilkan jadwal kelas 7A. Filter jenis pertemuan dan kelas juga bisa dipakai bersamaan, misalnya `jadwal praktikum STI2547176 kelas 7A`.

`matakuliahIndex` harus berstatus `ONLINE`. Jika belum ada pada database baru, jalankan hanya perintah `CREATE FULLTEXT INDEX matakuliahIndex IF NOT EXISTS` beserta klausa `FOR`-nya dari `scripts/import_queries.cypher`. Jangan jalankan bagian reset pada database yang sudah berisi data.

Jalankan uji backend dari folder `App` dengan `python -m unittest discover -s tests -v`.

## Impor Kurikulum 2025

Jalankan dari root repositori dengan koneksi Neo4j di `App/.env`. Gunakan workbook di root, bukan salinan lama di `Data/`.

```powershell
python App/import_kurikulum.py 'Kurikulum 2025.xlsx'
python App/import_kurikulum.py 'Kurikulum 2025.xlsx' --apply
```

Perintah pertama hanya memvalidasi SKS, padanan katalog, dan prasyarat. `--apply` memerlukan akses tulis. Impor ulang file yang sama tidak menduplikasi data; file dengan isi berbeda untuk tahun yang sudah diimpor ditolak agar revisi tidak meninggalkan relasi usang.

`Matakuliah` yang sudah ada menyimpan kode dan nama workbook, nama Inggris, kategori, bidang pilihan, dan aturan angkatan. Semester reguler melengkapi nilai yang masih kosong. `kode_mk`, jadwal, dan RPS tidak ditimpa. Prasyarat menggunakan relasi `MEMBUTUHKAN_PRASYARAT` yang sudah ada. `Kurikulum`, `SemesterKurikulum`, dan `SlotPilihan` menyimpan total dan alokasi SKS, dengan relasi langsung ke `Matakuliah`. `--apply` juga memindahkan data dari `EntriKurikulum` versi sebelumnya dan menghapus node perantara yang cocok dalam satu transaksi.

Bidang pilihan dibaca dari warna pada baris opsi dan legenda gambar di workbook, bukan dari kemiripan nama atau RPS. Contoh: “Apa saja mata kuliah pilihan bidang kecerdasan buatan pada semester 7?”, “Semester berapa angkatan 2025 mengambil Islam dan Keilmuan?”, atau “jadwal STI2547162” untuk mencari jadwal Teknologi Imersif lewat kode workbook.
