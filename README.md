# GraphRAG Akademik — UAS Basis Data Graf

Aplikasi lokal untuk mencari jadwal, Kurikulum 2025, prasyarat, dan materi RPS melalui chat dan visualisasi graf. Frontend React disajikan oleh Flask; data dan indeks pencarian disimpan di Neo4j. Groq digunakan untuk pertanyaan umum yang memerlukan GraphRAG.

## 1. Unduh proyek dan siapkan konfigurasi

Pasang **Git**, **Python 3.12 atau 3.13**, **Node.js 24 LTS** (termasuk npm), dan pilih **Docker dengan Compose** atau **Neo4j Desktop**. Semua perintah dijalankan dari root proyek kecuali jika disebut lain.

```sh
git clone https://github.com/amdrydho26/UAS_BDG_7A.git
cd UAS_BDG_7A
```

Salin file konfigurasi, lalu buka `App/.env` di editor:

| Windows (PowerShell) | macOS / Linux |
| --- | --- |
| `Copy-Item App/.env.example App/.env` | `cp App/.env.example App/.env` |

- Isi `NEO4J_PASSWORD` dengan kata sandi baru minimal delapan karakter. Untuk instalasi pertama, gunakan huruf dan angka agar mudah dipakai di kedua jalur. Samakan nilainya dengan kata sandi instance lokal.
- Untuk konfigurasi standar, biarkan `NEO4J_URI=bolt://127.0.0.1:7687`, `NEO4J_USERNAME=neo4j`, `NEO4J_DATABASE=neo4j`, dan `APP_PORT=5067`.
- Isi `GROQ_API_KEY` dengan kunci milik sendiri dari [Groq Console](https://console.groq.com/keys) untuk pertanyaan umum dan pencarian RPS lewat chat. Jika tersedia, tambahkan `GROQ_API_KEY_2` dan `GROQ_API_KEY_3` sebagai cadangan ketika Groq mengembalikan HTTP 429. Semua kunci boleh kosong untuk mencoba jadwal dan kurikulum dengan kueri langsung. FastEmbed mengunduh model embedding saat pencarian semantik pertama kali.
- Isi `AGNES_API_KEY` jika ingin menggunakan **agnes-3.0-flash**. Pilih Groq atau Agnes di kolom chat. Simpan kedua kredensial hanya di `App/.env`, bukan di frontend atau Git.

## 2. Nyalakan Neo4j

**Pilihan A — Docker.** Buka Docker Desktop atau jalankan Docker Engine, lalu:

```sh
docker compose --env-file App/.env up -d neo4j
docker compose --env-file App/.env logs -f neo4j
```

Tunggu Neo4j menampilkan `Started.`, lalu tekan `Ctrl+C` untuk keluar dari tampilan log saja. Neo4j Browser tersedia di <http://127.0.0.1:7474>. Masuk sebagai `neo4j` dengan kata sandi di `App/.env`. Data disimpan di volume Docker; `docker compose --env-file App/.env down` menghentikan Neo4j tanpa menghapus volume.

**Pilihan B — Neo4j Desktop.** Buat dan jalankan **instance lokal baru**, pilih Neo4j **5.26 LTS** atau versi yang lebih baru dengan vector index, dan tetapkan kata sandi yang sama dengan `App/.env`. Gunakan database kosong bernama `neo4j`. Jika Desktop memberi port Bolt selain `7687`, ubah `NEO4J_URI` mengikuti alamatnya. Jangan menjalankan Desktop dan Docker sekaligus pada port yang sama.

## 3. Impor database yang disertakan

Snapshot `Data/neo4j/akademik.json.gz` sudah memuat jadwal, RPS beserta embedding, serta Kurikulum 2025 dan relasi prasyarat. Tidak perlu menyalin CSV ke folder Neo4j, memasang APOC, atau membuat embedding ulang. Importer membuat constraint, indeks full-text, dan indeks vektor; importer **menolak target yang sudah berisi node** dan tidak menghapus data lama.

**Windows — PowerShell:**

```powershell
python -m venv App/.venv
.\App\.venv\Scripts\python.exe -m pip install -r App/requirements.txt
.\App\.venv\Scripts\python.exe App/graph_snapshot.py import
```

**macOS / Linux:**

```sh
python3 -m venv App/.venv
App/.venv/bin/python -m pip install -r App/requirements.txt
App/.venv/bin/python App/graph_snapshot.py import
```

Impor awal menghasilkan **1.628 node dan 2.637 relasi**. Termasuk di dalamnya 63 mata kuliah, 256 jadwal, 666 potongan RPS, serta tiga slot pilihan. Jika harus mengulang dari awal, siapkan instance kosong baru; jangan jalankan blok `DETACH DELETE` dari skrip Cypher lama.

## 4. Jalankan aplikasi

**Windows:** Jalankan `./run.bat` dari PowerShell atau `run.bat` dari Command Prompt. Launcher memasang dependensi frontend bila belum ada, membangun React, lalu menjalankan Flask.

**macOS / Linux** (atau jika ingin build manual di Windows):

```sh
npm --prefix frontend ci
npm --prefix frontend run build
App/.venv/bin/python App/app.py
```

Di Windows, gunakan `npm.cmd` bila PowerShell memblokir `npm.ps1`, dan jalankan `.\App\.venv\Scripts\python.exe App/app.py` untuk baris terakhir.

Buka **<http://127.0.0.1:5067>**. Coba pertanyaan berikut:

- `Apa saja mata kuliah pilihan AI semester 7?` → Internet of Things, Pembelajaran Mendalam, dan Visi Komputer.
- `kapan praktikum teknologi imersif kelas 7A?` → Jadwal dari graf tanpa panggilan Groq.
- `Apa materi Teknologi Imersif pada minggu ke-3?` → Menggunakan model yang dipilih di chat; unduhan model embedding pertama bisa memakan waktu.

Di [status sistem](http://127.0.0.1:5067/api/status), cek `neo4j_ready: true` dan `vector.state: "ONLINE"`. Jika gagal terhubung, periksa port Bolt, nama database, dan kata sandi. Untuk Docker, mengubah kata sandi di `App/.env` setelah volume dibuat **tidak** otomatis mengubah akun Neo4j yang tersimpan.

## Ekspor ulang dan persiapan publikasi GitHub

Jika data graf berubah, arahkan `App/.env` ke Neo4j sumber, kemudian jalankan dengan Python environment yang sama:

```sh
python App/graph_snapshot.py export backups/akademik-baru.json.gz
```

Ganti `python` dengan executable di virtual environment jika belum diaktifkan. Ekspor membaca graf tanpa mengubahnya, tidak menimpa file yang sudah ada, dan tidak mengekspor akun Neo4j, kata sandi koneksi, atau API key. Untuk impor file lain, berikan path-nya ke `import`. Setelah meninjau isi dan menguji snapshot baru di instance kosong, ganti `Data/neo4j/akademik.json.gz` jika snapshot itu memang boleh dibagikan.

- Jangan commit `App/.env`, log, atau backup pribadi. Jika suatu kredensial pernah masuk riwayat Git, rotasi kredensial tersebut; `.gitignore` tidak menghapus riwayat.
- Sebelum membuat repo publik, pastikan Anda punya izin untuk membagikan jadwal, data dosen, dokumen RPS, dan workbook kurikulum. Mengeluarkan snapshot saja tidak cukup jika sumber data juga masih tersimpan di repositori.
- **GitHub adalah tempat membagikan source code, bukan host aplikasi ini.** Jalankan aplikasi dan Neo4j hanya di perangkat lokal. NeoVis menerima koneksi Neo4j dari backend, termasuk kata sandinya; jangan gunakan kredensial produksi, port forwarding, tunnel publik, atau deployment publik tanpa mendesain ulang akses graf dan autentikasinya.

Setelah meninjau data dan perubahan yang boleh dibagikan, siapkan commit dari root proyek:

```sh
git status --short
git add -A
git diff --cached --name-status
```

Pastikan `README.md`, source code, `App/.env.example`, `compose.yaml`, dan `Data/neo4j/akademik.json.gz` ikut, tetapi rahasia dan log tidak. Jika daftar sudah benar dan `git remote -v` menunjuk ke repo Anda, jalankan:

```sh
git commit -m "Siapkan instalasi lokal dan snapshot Neo4j"
git push -u origin main
```

Detail query dan impor workbook: [App/README.md](App/README.md).