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
- `AGNES_API_KEY` (opsional, untuk `agnes-3.0-flash`)
- `APP_PORT` (default `5067`)

Untuk menambahkan key cadangan, isi `GROQ_API_KEY_2` dan `GROQ_API_KEY_3` di `App/.env`, lalu mulai ulang backend. Setiap panggilan Groq dimulai dari key pertama yang terisi. HTTP 429 memicu percobaan dengan key berikutnya; key kosong dan duplikat dilewati. Jika semua key terkena 429, tunggu kuota pulih. Key dalam organisasi atau proyek yang berbagi kuota bisa terkena batas yang sama.

Endpoint API: `/api/health`, `/api/status`, `/api/schema`, `/api/neo4j-config`, `/api/ask`, `/api/ask_stream`.

Pilih **Groq · gpt-oss-120b** atau **Agnes · agnes-3.0-flash** di kolom chat. Isi `AGNES_API_KEY` di `.env` backend dan mulai ulang aplikasi sebelum menggunakan Agnes. Key tidak dikirim ke browser. Jangan simpan kredensial di repo. Agnes menggunakan `https://apihub.agnes-ai.com/v1`; untuk pertanyaan GraphRAG, provider terpilih menerima pertanyaan dan bukti yang diperlukan untuk menyusun jawaban. Kueri langsung seperti jadwal tidak membutuhkan model.

Kedua endpoint chat menerima JSON seperti `{"question":"Apa materi minggu ke-3 Basis Data Graf?","provider":"agnes"}`. Nilai `provider` yang didukung adalah `groq` dan `agnes`; jika dihilangkan, default-nya `groq`. Tidak ada perpindahan otomatis antarprovider. `/api/status` melaporkan `agnes_configured` untuk menandakan key terisi, bukan bahwa key sudah tervalidasi.

Backend menyajikan build React dari `frontend/dist`. Jalankan `npm run build` di folder `frontend` bila ingin build manual.

Untuk pertanyaan jadwal langsung, backend mencari nama atau kode persis dulu, lalu memakai indeks full-text `matakuliahIndex` untuk mencari kandidat typo. Jika nama belum bisa dipastikan, chat menampilkan pilihan atau meminta nama lengkap. Jadwal dicari berdasarkan kode resmi tanpa Vector Search RPS. Pertanyaan lain tetap mengikuti alur GraphRAG.

- `kapan jadwal teknologi immersive` menampilkan jadwal untuk semua kelas yang tercatat. `immersive` juga dicari sebagai `imersif`.
- `kapan praktikum teknologi immersive` menampilkan sesi praktikum saja. Gunakan `jadwal teori ...` untuk sesi teori.
- `kapan jadwal teknolgi imersve kelas 7A` hanya menampilkan jadwal kelas 7A. Filter jenis pertemuan dan kelas juga bisa dipakai bersamaan, misalnya `jadwal praktikum STI2547176 kelas 7A`.
- `Jadwal kuliah kelas 7B hari Senin` langsung memfilter kelas dan hari di Neo4j. Tanpa menyebut hari, misalnya `jadwal kelas 7B`, hasil mencakup seluruh hari. Kedua bentuk ini tidak memerlukan Groq, indeks nama mata kuliah, atau pencarian semantik RPS.

`matakuliahIndex` harus berstatus `ONLINE`. Jika belum ada pada database baru, jalankan hanya perintah `CREATE FULLTEXT INDEX matakuliahIndex IF NOT EXISTS` beserta klausa `FOR`-nya dari `scripts/import_queries.cypher`. Jangan jalankan bagian reset pada database yang sudah berisi data.

Jalankan uji backend dari folder `App` dengan `python -m unittest discover -s tests -v`.

## Menilai kualitas jawaban

`/api/ask` dan `/api/ask_stream` memakai alur yang sama. Untuk pertanyaan yang tidak ditangani kueri langsung, GraphRAG mencoba memperbaiki Cypher satu kali jika validasi gagal, Neo4j menolak pernyataan, atau hasil tidak berisi nilai yang bisa dipakai. Perbaikan tetap menerima pertanyaan asli dan diminta mempertahankan semua filter. Angka `0` dianggap hasil sah, bukan hasil kosong.

Jika salah satu pencarian gagal, hasil dari sumber lain tetap ditampilkan dengan pemberitahuan. Cuplikan RPS membantu menjawab materi dan topik, tetapi tidak menggantikan data graf untuk jadwal, ruangan, atau ketentuan kurikulum. Jika ringkasan gagal, periksa **Data mentah** untuk hasil graf atau **Konteks semantik** untuk cuplikan RPS. Pemberitahuan juga tersedia di field `warnings` pada respons API.

Dari folder `App`, jalankan evaluasi terhadap Neo4j dan provider yang dikonfigurasi di `.env`:

```powershell
python evaluate_answers.py --stream
python evaluate_answers.py --url http://127.0.0.1:5067 --stream
python evaluate_answers.py --stream --provider agnes --case rps
python evaluate_answers.py --case jumlah --case ruangan --repeat 3
```

Tanpa `--url`, evaluasi memuat kode Flask dari folder kerja, bukan server yang sedang berjalan. Kasus mencakup jadwal, filter gabungan, jumlah sesi, dosen, ruang kosong, SKS, prasyarat, materi RPS, pustaka, dan pertanyaan di luar cakupan. Evaluasi memeriksa fakta pada jawaban dan bukti; ekspektasinya mengikuti dataset akademik saat ini. Gangguan layanan tidak dihitung sebagai jawaban benar. Jika mendapat HTTP 429, ulangi kasus setelah kuota provider pulih.

## Impor Kurikulum 2025

Jalankan dari root repositori dengan koneksi Neo4j di `App/.env`. Gunakan workbook di root, bukan salinan lama di `Data/`.

```powershell
python App/import_kurikulum.py 'Kurikulum 2025.xlsx'
python App/import_kurikulum.py 'Kurikulum 2025.xlsx' --apply
```

Perintah pertama hanya memvalidasi SKS, padanan katalog, dan prasyarat. `--apply` memerlukan akses tulis. Impor ulang file yang sama tidak menduplikasi data; file dengan isi berbeda untuk tahun yang sudah diimpor ditolak agar revisi tidak meninggalkan relasi usang.

`Matakuliah` yang sudah ada menyimpan kode dan nama workbook, nama Inggris, kategori, bidang pilihan, dan aturan angkatan. Semester reguler melengkapi nilai yang masih kosong. `kode_mk`, jadwal, dan RPS tidak ditimpa. Prasyarat menggunakan relasi `MEMBUTUHKAN_PRASYARAT` yang sudah ada. `Kurikulum`, `SemesterKurikulum`, dan `SlotPilihan` menyimpan total dan alokasi SKS, dengan relasi langsung ke `Matakuliah`. `--apply` juga memindahkan data dari `EntriKurikulum` versi sebelumnya dan menghapus node perantara yang cocok dalam satu transaksi.

Bidang pilihan dibaca dari warna pada baris opsi dan legenda gambar di workbook, bukan dari kemiripan nama atau RPS. Contoh: “Apa saja mata kuliah pilihan bidang kecerdasan buatan pada semester 7?”, “Semester berapa angkatan 2025 mengambil Islam dan Keilmuan?”, atau “jadwal STI2547162” untuk mencari jadwal Teknologi Imersif lewat kode workbook.

Pada Kurikulum 2025, setiap semester 5–7 memiliki satu slot pilihan 3 SKS dan setiap opsi berbobot 3 SKS. Jadi susunan reguler memuat satu mata kuliah pilihan pada masing-masing semester tersebut. `Kurikulum.jumlah_opsi` adalah ukuran katalog, bukan batas KRS. Jika data slot atau SKS opsi tidak cukup, backend tidak menyimpulkan jumlah yang harus dipilih.
