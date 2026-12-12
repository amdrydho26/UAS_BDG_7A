// ==============================================================================
// PANDUAN IMPORT DATA RPS & VECTOR INDEX NEO4J (HYBRID GRAPHRAG)
// Prasyarat:
//   1. Jalankan: python scripts/extract_rps.py (sudah menghasilkan Data/csv/rps_*.csv)
//   2. Salin seluruh file rps_*.csv dari Data/csv/ ke folder import Neo4j DBMS Anda:
//      C:\Users\ASUS\.Neo4jDesktop2\Data\dbmss\<dbms-id>\import\
//   3. Jalankan setiap blok di bawah ini satu per satu di Neo4j Browser.
// ==============================================================================


// ------------------------------------------------------------------------------
// BAGIAN 1: CONSTRAINT & NATIVE VECTOR INDEX (Jalankan satu per satu)
// ------------------------------------------------------------------------------

// 1.1 Constraint CPL
CREATE CONSTRAINT unique_cpl IF NOT EXISTS
FOR (c:CPL) REQUIRE c.kode_cpl IS UNIQUE;

// 1.2 Constraint CPMK
CREATE CONSTRAINT unique_cpmk IF NOT EXISTS
FOR (cp:CPMK) REQUIRE cp.cpmk_id IS UNIQUE;

// 1.3 Constraint Pertemuan
CREATE CONSTRAINT unique_pertemuan IF NOT EXISTS
FOR (p:Pertemuan) REQUIRE p.pertemuan_id IS UNIQUE;

// 1.4 Constraint Pustaka
CREATE CONSTRAINT unique_pustaka IF NOT EXISTS
FOR (ref:Pustaka) REQUIRE ref.pustaka_id IS UNIQUE;

// 1.5 Constraint ChunkRPS (node vektor)
CREATE CONSTRAINT unique_chunk_rps IF NOT EXISTS
FOR (ch:ChunkRPS) REQUIRE ch.chunk_id IS UNIQUE;

// 1.6 Vector Index untuk ChunkRPS (384 dimensi, cosine similarity)
CREATE VECTOR INDEX rps_chunk_embedding IF NOT EXISTS
FOR (ch:ChunkRPS) ON (ch.embedding)
OPTIONS {
  indexConfig: {
    `vector.dimensions`: 384,
    `vector.similarity_function`: 'cosine'
  }
};


// ------------------------------------------------------------------------------
// BAGIAN 2: UPDATE METADATA RPS PADA NODE :Matakuliah
// ------------------------------------------------------------------------------

// 2.1 Tambahkan deskripsi_mk, koordinator_rps, tahun_ajaran_rps, kode_mk_rps
LOAD CSV WITH HEADERS FROM 'file:///rps_mk_meta.csv' AS row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
SET m.deskripsi_mk = row.deskripsi_mk,
    m.koordinator_rps = row.koordinator_rps,
    m.tahun_ajaran_rps = row.tahun_ajaran_rps,
    m.kode_mk_rps = row.kode_mk_rps
RETURN count(m) AS mk_rps_diperbarui;


// ------------------------------------------------------------------------------
// BAGIAN 3: LOAD NODE :CPL, :CPMK, :Pertemuan, :Pustaka & RELASINYA
// ------------------------------------------------------------------------------

// 3.1 Load CPL unik
LOAD CSV WITH HEADERS FROM 'file:///rps_cpl.csv' AS row
MERGE (c:CPL {kode_cpl: row.kode_cpl})
SET c.name = row.name,
    c.deskripsi = row.deskripsi
RETURN count(c) AS total_cpl;

// 3.2 Hubungkan Matakuliah -> CPL (MENDUKUNG_CPL)
LOAD CSV WITH HEADERS FROM 'file:///rps_mk_cpl.csv' AS row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MATCH (c:CPL {kode_cpl: row.kode_cpl})
MERGE (m)-[r:MENDUKUNG_CPL]->(c)
RETURN count(r) AS relasi_mk_cpl;

// 3.3 Load CPMK & hubungkan Matakuliah -> CPMK (MEMILIKI_CPMK)
LOAD CSV WITH HEADERS FROM 'file:///rps_cpmk.csv' AS row
MERGE (cp:CPMK {cpmk_id: row.cpmk_id})
SET cp.kode_cpmk = row.kode_cpmk,
    cp.name = row.name,
    cp.deskripsi = row.deskripsi
WITH cp, row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MERGE (m)-[r:MEMILIKI_CPMK]->(cp)
RETURN count(r) AS relasi_mk_cpmk;

// 3.4 Load Pertemuan Mingguan & hubungkan Matakuliah -> Pertemuan (MEMILIKI_PERTEMUAN)
LOAD CSV WITH HEADERS FROM 'file:///rps_pertemuan.csv' AS row
MERGE (p:Pertemuan {pertemuan_id: row.pertemuan_id})
SET p.name = row.name,
    p.minggu_ke = toInteger(row.minggu_ke),
    p.sub_cpmk = row.sub_cpmk,
    p.materi = row.materi,
    p.pembelajaran = row.pembelajaran,
    p.durasi = row.durasi,
    p.teknik_penilaian = row.teknik_penilaian,
    p.indikator = row.indikator,
    p.bobot = row.bobot
WITH p, row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MERGE (m)-[r:MEMILIKI_PERTEMUAN]->(p)
RETURN count(r) AS relasi_mk_pertemuan;

// 3.5 Load Pustaka unik
LOAD CSV WITH HEADERS FROM 'file:///rps_pustaka.csv' AS row
MERGE (ref:Pustaka {pustaka_id: row.pustaka_id})
SET ref.name = row.name,
    ref.referensi = row.referensi
RETURN count(ref) AS total_pustaka;

// 3.6 Hubungkan Matakuliah -> Pustaka (MEREFERENSI)
LOAD CSV WITH HEADERS FROM 'file:///rps_mk_pustaka.csv' AS row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MATCH (ref:Pustaka {pustaka_id: row.pustaka_id})
MERGE (m)-[r:MEREFERENSI]->(ref)
SET r.jenis = row.jenis
RETURN count(r) AS relasi_mk_pustaka;


// ------------------------------------------------------------------------------
// BAGIAN 4: LOAD NODE :ChunkRPS BESERTA VEKTOR EMBEDDING (384-DIMENSI)
// ------------------------------------------------------------------------------

// 4.1 Load chunk teks, relasi ke Matakuliah, dan simpan properti vektor ke Vector Index
LOAD CSV WITH HEADERS FROM 'file:///rps_chunks.csv' AS row
MERGE (ch:ChunkRPS {chunk_id: row.chunk_id})
SET ch.kode_mk = row.kode_mk,
    ch.nama_mk = row.nama_mk,
    ch.tipe = row.tipe,
    ch.minggu_ke = toInteger(row.minggu_ke),
    ch.teks = row.teks
WITH ch, row
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MERGE (ch)-[:BAGIAN_DARI_RPS]->(m)
WITH ch, [x IN split(row.embedding, '|') | toFloat(x)] AS vec
CALL db.create.setNodeVectorProperty(ch, 'embedding', vec);


// ------------------------------------------------------------------------------
// BAGIAN 5: VERIFIKASI HASIL IMPORT & STATUS VECTOR INDEX
// ------------------------------------------------------------------------------

// 5.1 Cek status index (pastikan rps_chunk_embedding berstatus ONLINE)
SHOW VECTOR INDEXES;

// 5.2 Cek jumlah node dan relasi RPS yang masuk
MATCH (m:Matakuliah)
WHERE m.tahun_ajaran_rps IS NOT NULL
RETURN m.kode_mk AS kode_mk,
       m.nama_mk AS nama_mk,
       count { (m)-[:MENDUKUNG_CPL]->() } AS jml_cpl,
       count { (m)-[:MEMILIKI_CPMK]->() } AS jml_cpmk,
       count { (m)-[:MEMILIKI_PERTEMUAN]->() } AS jml_pertemuan,
       count { (m)-[:MEREFERENSI]->() } AS jml_pustaka,
       count { (:ChunkRPS)-[:BAGIAN_DARI_RPS]->(m) } AS jml_chunk
ORDER BY m.nama_mk;
