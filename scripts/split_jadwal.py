import pdfplumber
import re
import csv
import os

pdf_path = os.path.join("Data", "Jadwal Kuliah 2026-2027.pdf")
output_dir = os.path.join("Data", "csv")
os.makedirs(output_dir, exist_ok=True)

print(f"Reading PDF from: {pdf_path}...")
all_rows = []
with pdfplumber.open(pdf_path) as pdf:
    for page_idx, page in enumerate(pdf.pages):
        tables = page.extract_tables()
        for t in tables:
            for row in t:
                # Lewati baris header tabel jika ada
                if row == ['Hari', 'Jam', 'Jenis Pertemuan', 'Matakuliah', 'Kelas', 'Ruangan', 'Dosen']:
                    continue
                all_rows.append(row)

print(f"Total baris data terekstrak dari PDF: {len(all_rows)}")

# ==========================================
# 1. PARSING DAN EKSTRAKSI ENTITAS
# ==========================================

# a. Koleksi Dosen
dosen_map = {}  # nama -> dosen_id
dosen_list = []

# b. Koleksi Matakuliah
# kode -> {nama, sks_teori, sks_praktikum, total_sks}
mk_map = {}

# c. Koleksi Kelas
kelas_set = set()

# d. Koleksi Ruangan
# kode_ruangan -> {gedung, kategori}
ruangan_map = {}

# e. Koleksi Jadwal
jadwal_rows = []
jadwal_dosen_rows = []
flat_rows = []

# Kumpulkan semua nama dosen terlebih dahulu untuk indexing D001, D002...
all_lecturer_names = set()
for r in all_rows:
    dosen_raw = r[6].strip()
    if "/" in dosen_raw:
        for p in dosen_raw.split("/"):
            all_lecturer_names.add(p.strip())
    else:
        all_lecturer_names.add(dosen_raw)

sorted_lecturers = sorted(list(all_lecturer_names))
for idx, dname in enumerate(sorted_lecturers, 1):
    did = f"D{idx:03d}"
    dosen_map[dname] = did
    dosen_list.append({"dosen_id": did, "nama_dosen": dname})

# Kumpulkan matakuliah dan tipe pertemuannya
for r in all_rows:
    mk_raw = r[3].strip()
    m = re.match(r'^([A-Z0-9]+)\s*-\s*(.+)$', mk_raw)
    kode_mk = m.group(1).strip()
    nama_mk = m.group(2).strip()
    
    jenis_raw = r[2].strip()  # 'Teori - 2 SKS', 'Praktikum - 1 SKS', dll
    m_jenis = re.match(r'^(Teori|Praktikum)\s*-\s*(\d+)\s*SKS$', jenis_raw)
    tipe_pert = m_jenis.group(1)
    sks_val = int(m_jenis.group(2))
    
    if kode_mk not in mk_map:
        mk_map[kode_mk] = {
            "kode_mk": kode_mk,
            "nama_mk": nama_mk,
            "sks_teori": 0,
            "sks_praktikum": 0,
            "total_sks": 0
        }
    
    if tipe_pert == "Teori":
        mk_map[kode_mk]["sks_teori"] = max(mk_map[kode_mk]["sks_teori"], sks_val)
    elif tipe_pert == "Praktikum":
        mk_map[kode_mk]["sks_praktikum"] = max(mk_map[kode_mk]["sks_praktikum"], sks_val)

for kmk, v in mk_map.items():
    v["total_sks"] = v["sks_teori"] + v["sks_praktikum"]

# Kumpulkan ruangan dan kelas
for r in all_rows:
    kelas = r[4].strip()
    kelas_set.add(kelas)
    
    ruang_raw = r[5].strip()
    parts = ruang_raw.split(" - ")
    kode_ruang = parts[0].strip()
    gedung = parts[1].strip() if len(parts) > 1 else ""
    kategori = "Laboratorium" if "LAB" in kode_ruang.upper() else "Kelas Teori"
    if kode_ruang not in ruangan_map:
        ruangan_map[kode_ruang] = {
            "kode_ruangan": kode_ruang,
            "gedung": gedung,
            "kategori": kategori
        }

# Proses Jadwal Sesi (1 baris PDF = 1 Jadwal Sesi)
for idx, r in enumerate(all_rows, 1):
    jadwal_id = f"JAD{idx:03d}"
    hari = r[0].strip()
    
    jam_raw = r[1].strip()
    jam_parts = jam_raw.split(" - ")
    jam_mulai = jam_parts[0].strip()
    jam_selesai = jam_parts[1].strip()
    
    jenis_raw = r[2].strip()
    m_jenis = re.match(r'^(Teori|Praktikum)\s*-\s*(\d+)\s*SKS$', jenis_raw)
    tipe_pertemuan = m_jenis.group(1)
    sks = int(m_jenis.group(2))
    
    mk_raw = r[3].strip()
    m_mk = re.match(r'^([A-Z0-9]+)\s*-\s*(.+)$', mk_raw)
    kode_mk = m_mk.group(1).strip()
    nama_mk = m_mk.group(2).strip()
    
    kelas = r[4].strip()
    
    ruang_raw = r[5].strip()
    kode_ruang = ruang_raw.split(" - ")[0].strip()
    gedung = ruang_raw.split(" - ")[1].strip()
    
    dosen_raw = r[6].strip()
    dosen_ids = []
    if "/" in dosen_raw:
        for p in dosen_raw.split("/"):
            p_name = p.strip()
            d_id = dosen_map[p_name]
            dosen_ids.append(d_id)
            jadwal_dosen_rows.append({"jadwal_id": jadwal_id, "dosen_id": d_id})
    else:
        d_id = dosen_map[dosen_raw]
        dosen_ids.append(d_id)
        jadwal_dosen_rows.append({"jadwal_id": jadwal_id, "dosen_id": d_id})
    
    jadwal_rows.append({
        "jadwal_id": jadwal_id,
        "hari": hari,
        "jam_mulai": jam_mulai,
        "jam_selesai": jam_selesai,
        "tipe_pertemuan": tipe_pertemuan,
        "sks": sks,
        "kode_mk": kode_mk,
        "nama_kelas": kelas,
        "kode_ruangan": kode_ruang,
        "dosen_id": ";".join(dosen_ids)
    })
    
    flat_rows.append({
        "jadwal_id": jadwal_id,
        "hari": hari,
        "jam_mulai": jam_mulai,
        "jam_selesai": jam_selesai,
        "tipe_pertemuan": tipe_pertemuan,
        "sks": sks,
        "kode_mk": kode_mk,
        "nama_mk": nama_mk,
        "nama_kelas": kelas,
        "kode_ruangan": kode_ruang,
        "gedung": gedung,
        "dosen_pengampu": dosen_raw
    })

# ==========================================
# 2. WRITE TO CSV FILES
# ==========================================

# 1. matakuliah.csv
with open(os.path.join(output_dir, "matakuliah.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["kode_mk", "nama_mk", "sks_teori", "sks_praktikum", "total_sks"])
    writer.writeheader()
    for kmk in sorted(mk_map.keys()):
        writer.writerow(mk_map[kmk])

# 2. dosen.csv
with open(os.path.join(output_dir, "dosen.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["dosen_id", "nama_dosen"])
    writer.writeheader()
    for d in dosen_list:
        writer.writerow(d)

# 3. kelas.csv
kelas_list = []
for k in sorted(list(kelas_set)):
    sem = int(k[0]) if k[0].isdigit() else 0
    kelas_list.append({"nama_kelas": k, "semester": sem})

with open(os.path.join(output_dir, "kelas.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["nama_kelas", "semester"])
    writer.writeheader()
    for k in kelas_list:
        writer.writerow(k)

# 4. ruangan.csv
with open(os.path.join(output_dir, "ruangan.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["kode_ruangan", "gedung", "kategori"])
    writer.writeheader()
    for kr in sorted(ruangan_map.keys()):
        writer.writerow(ruangan_map[kr])

# 5. jadwal.csv
with open(os.path.join(output_dir, "jadwal.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "jadwal_id", "hari", "jam_mulai", "jam_selesai", "tipe_pertemuan", "sks",
        "kode_mk", "nama_kelas", "kode_ruangan", "dosen_id"
    ])
    writer.writeheader()
    for j in jadwal_rows:
        writer.writerow(j)

# 6. jadwal_dosen.csv (relasi banyak-ke-banyak untuk team teaching)
with open(os.path.join(output_dir, "jadwal_dosen.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["jadwal_id", "dosen_id"])
    writer.writeheader()
    for jd in jadwal_dosen_rows:
        writer.writerow(jd)

# 7. jadwal_lengkap.csv (flat denormalized table untuk audit visual)
with open(os.path.join(output_dir, "jadwal_lengkap.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "jadwal_id", "hari", "jam_mulai", "jam_selesai", "tipe_pertemuan", "sks",
        "kode_mk", "nama_mk", "nama_kelas", "kode_ruangan", "gedung", "dosen_pengampu"
    ])
    writer.writeheader()
    for fl in flat_rows:
        writer.writerow(fl)

print("Semua tabel CSV berhasil dibuat di Data/csv/:")
print(f" - matakuliah.csv   : {len(mk_map)} baris")
print(f" - dosen.csv        : {len(dosen_list)} baris")
print(f" - kelas.csv        : {len(kelas_list)} baris")
print(f" - ruangan.csv      : {len(ruangan_map)} baris")
print(f" - jadwal.csv       : {len(jadwal_rows)} baris")
print(f" - jadwal_dosen.csv : {len(jadwal_dosen_rows)} relasi")
print(f" - jadwal_lengkap.csv: {len(flat_rows)} baris")
