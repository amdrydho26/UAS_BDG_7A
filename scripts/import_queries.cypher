// ==============================================================================
// PANDUAN IMPORT CYPHER LENGKAP: RESET, CONSTRAINT, LOAD, & RELASI
// ==============================================================================

// ------------------------------------------------------------------------------
// BAGIAN 0: RESET / HAPUS SEMUA DATA & CONSTRAINT (MULAI DARI NOL)
// ------------------------------------------------------------------------------

// 0.1 Hapus semua Node dan Relasi di database
MATCH (n) DETACH DELETE n;

// 0.2 Hapus semua Constraint lama (opsional jika ingin reset total)
DROP CONSTRAINT unique_matakuliah IF EXISTS;
DROP CONSTRAINT unique_dosen IF EXISTS;
DROP CONSTRAINT unique_kelas IF EXISTS;
DROP CONSTRAINT unique_ruangan IF EXISTS;
DROP CONSTRAINT unique_jadwal IF EXISTS;


// ------------------------------------------------------------------------------
// BAGIAN 1: MEMBUAT CONSTRAINT & INDEX (Jalankan satu per satu)
// ------------------------------------------------------------------------------

// 1.1 Constraint Matakuliah
CREATE CONSTRAINT unique_matakuliah IF NOT EXISTS
FOR (m:Matakuliah) REQUIRE m.kode_mk IS UNIQUE;

// 1.2 Constraint Dosen
CREATE CONSTRAINT unique_dosen IF NOT EXISTS
FOR (d:Dosen) REQUIRE d.dosen_id IS UNIQUE;

// 1.3 Constraint Kelas
CREATE CONSTRAINT unique_kelas IF NOT EXISTS
FOR (k:Kelas) REQUIRE k.nama_kelas IS UNIQUE;

// 1.4 Constraint Ruangan
CREATE CONSTRAINT unique_ruangan IF NOT EXISTS
FOR (r:Ruangan) REQUIRE r.kode_ruangan IS UNIQUE;

// 1.5 Constraint Jadwal
CREATE CONSTRAINT unique_jadwal IF NOT EXISTS
FOR (j:Jadwal) REQUIRE j.jadwal_id IS UNIQUE;

CREATE FULLTEXT INDEX matakuliahIndex IF NOT EXISTS
FOR (m:Matakuliah) ON EACH [m.nama_mk];


// ------------------------------------------------------------------------------
// BAGIAN 2: LOAD DATA NODE
// Catatan: Properti 'name' ditambahkan pada setiap node agar Neo4j Browser
// otomatis menampilkan teks yang Anda inginkan di dalam lingkaran visual!
// ------------------------------------------------------------------------------

// 2.1 Load Mata Kuliah (Tampilan: Nama MK)
LOAD CSV WITH HEADERS FROM 'file:///matakuliah.csv' AS row
MERGE (m:Matakuliah {kode_mk: row.kode_mk})
ON CREATE SET 
    m.name = row.nama_mk,
    m.nama_mk = row.nama_mk,
    m.sks_teori = toInteger(row.sks_teori),
    m.sks_praktikum = toInteger(row.sks_praktikum),
    m.total_sks = toInteger(row.total_sks);

// 2.2 Load Dosen (Tampilan: Nama Dosen)
LOAD CSV WITH HEADERS FROM 'file:///dosen.csv' AS row
MERGE (d:Dosen {dosen_id: row.dosen_id})
ON CREATE SET 
    d.name = row.nama_dosen,
    d.nama_dosen = row.nama_dosen;

// 2.3 Load Kelas (Tampilan: Nama Kelas)
LOAD CSV WITH HEADERS FROM 'file:///kelas.csv' AS row
MERGE (k:Kelas {nama_kelas: row.nama_kelas})
ON CREATE SET 
    k.name = row.nama_kelas,
    k.semester = toInteger(row.semester);

// 2.4 Load Ruangan (Tampilan: Kode Ruangan)
LOAD CSV WITH HEADERS FROM 'file:///ruangan.csv' AS row
MERGE (r:Ruangan {kode_ruangan: row.kode_ruangan})
ON CREATE SET 
    r.name = row.kode_ruangan,
    r.kode_ruangan = row.kode_ruangan,
    r.gedung = row.gedung,
    r.kategori = row.kategori;

// 2.5 Load Jadwal (Tampilan: ID Jadwal)
LOAD CSV WITH HEADERS FROM 'file:///jadwal.csv' AS row
MERGE (j:Jadwal {jadwal_id: row.jadwal_id})
ON CREATE SET 
    j.name = row.jadwal_id,
    j.jadwal_id = row.jadwal_id,
    j.hari = row.hari,
    j.jam_mulai = row.jam_mulai,
    j.jam_selesai = row.jam_selesai,
    j.tipe_pertemuan = row.tipe_pertemuan,
    j.sks = toInteger(row.sks);


// ------------------------------------------------------------------------------
// BAGIAN 3: HUBUNGKAN RELASI ANTAR NODE (Jalankan satu per satu)
// ------------------------------------------------------------------------------

// 3.1 Relasi Jadwal -> Matakuliah (BAGIAN_DARI)
LOAD CSV WITH HEADERS FROM 'file:///jadwal.csv' AS row
MATCH (j:Jadwal {jadwal_id: row.jadwal_id})
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MERGE (j)-[:BAGIAN_DARI]->(m);

// 3.2 Relasi Jadwal -> Kelas (UNTUK_KELAS) & Kelas -> Matakuliah (MENGAMBIL)
LOAD CSV WITH HEADERS FROM 'file:///jadwal.csv' AS row
MATCH (j:Jadwal {jadwal_id: row.jadwal_id})
MATCH (k:Kelas {nama_kelas: row.nama_kelas})
MATCH (m:Matakuliah {kode_mk: row.kode_mk})
MERGE (j)-[:UNTUK_KELAS]->(k)
MERGE (k)-[:MENGAMBIL]->(m);

// 3.3 Relasi Jadwal -> Ruangan (BERLANGSUNG_DI)
LOAD CSV WITH HEADERS FROM 'file:///jadwal.csv' AS row
MATCH (j:Jadwal {jadwal_id: row.jadwal_id})
MATCH (r:Ruangan {kode_ruangan: row.kode_ruangan})
MERGE (j)-[:BERLANGSUNG_DI]->(r);

// 3.4 Relasi Dosen -> Jadwal (MENGAMPU) & Dosen -> Matakuliah (MENGAJAR)
LOAD CSV WITH HEADERS FROM 'file:///jadwal_dosen.csv' AS row
MATCH (j:Jadwal {jadwal_id: row.jadwal_id})
MATCH (d:Dosen {dosen_id: row.dosen_id})
MERGE (d)-[:MENGAMPU]->(j)
WITH d, j
MATCH (j)-[:BAGIAN_DARI]->(m:Matakuliah)
MERGE (d)-[:MENGAJAR]->(m);
