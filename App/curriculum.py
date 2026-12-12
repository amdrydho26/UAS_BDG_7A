"""Answer common curriculum questions directly from the imported graph."""
import json
import re

from core import read_db


_FIELDS = {
    'artificial intelligence': ('artificial intelligence', 'kecerdasan buatan', 'ai'),
    'network, communication & security': ('network communication security', 'jaringan komunikasi keamanan',
                                         'jaringan komunikasi dan keamanan', 'network communication and security'),
    'platform-based development': ('platform based development', 'pengembangan berbasis platform'),
}
_ELECTIVE_LIST = re.compile(
    r'(?:(?:apa(?:kah)? saja|apa|daftar|sebutkan) )?(?:mk|matkul|mata kuliah) pilihan (.+?)'
    r'(?: (?:di |dalam |pada )?kurikulum(?: \d{4})?)?'
)
_FIELD_PREFIX = r'(?:(?:di )?bidang |peminatan )'
_SEMESTER = r'semester (?:ke[- ]?)?([1-8])'
_SEMESTER_FIRST = re.compile(rf'(?:di |pada |untuk )?{_SEMESTER}(?: {_FIELD_PREFIX}(.+))?')
_SEMESTER_SUFFIX = re.compile(
    rf' (?:yang (?:(?:bisa|dapat) (?:saya |kami |kita )?(?:ambil|diambil)|tersedia|ditawarkan) )?'
    rf'(?:di |pada |untuk )?{_SEMESTER}$'
)
_ELECTIVE_COURSE = r'(?:mk|matkul|mata ?kuliah) pilihan'
_TAKE = r'(?:mengambil|ambil|diambil|memilih|pilih|dipilih)'
_ELECTIVE_LOAD = re.compile(
    rf'\b(?:boleh(?:kah)?|bisa(?:kah)?|dapat(?:kah)?|harus(?:kah)?|wajib(?:kah)?)\b.*\b{_TAKE}\b.*\b{_ELECTIVE_COURSE}\b'
    rf'|\b(?:maksimal|maksimum|minimal|minimum|batas|lebih dari)\b.*\b{_ELECTIVE_COURSE}\b'
    rf'|\bberapa(?:kah)?\b.*\b{_ELECTIVE_COURSE}\b.*\b{_TAKE}\b'
)


def _cell(value):
    return re.sub(r'([\\|`*_\[\]<>])', r'\\\1', ' '.join(str(value).split()))


def _summary(rows):
    row = rows[0]
    return (f"**Kurikulum {row['tahun']}: {row['total_sks']} SKS** "
            f"({row['sks_teori']} teori dan {row['sks_praktikum']} praktikum).\n\n"
            f"Total ini mencakup {row['jumlah_wajib']} mata kuliah wajib dan {row['jumlah_slot']} slot pilihan "
            f"({row['sks_slot_pilihan']} SKS), bukan seluruh {row['jumlah_opsi']} opsi pilihan.")


def _options(rows):
    first = rows[0]
    lines = [f"**Pilihan semester {first['semester']} — Kurikulum {first['tahun']}**",
             '', f"Alokasi slot: **{first['sks_slot']} SKS**.", '',
             '| Kode kurikulum | Mata kuliah | SKS teori | SKS praktikum |', '| --- | --- | --- | --- |']
    lines.extend(f"| {_cell(row['kode_kurikulum'])} | {_cell(row['nama_mk'])} | "
                 f"{row['sks_teori']} | {row['sks_praktikum']} |" for row in rows)
    return '\n'.join(lines)


def _field_options(rows):
    first = rows[0]
    heading = f"Mata kuliah pilihan bidang {_cell(first['bidang_pilihan'])}"
    if 'sks_slot' in first:
        heading += f" semester {first['semester']}"
    lines = [f"**{heading} — Kurikulum {first['tahun']}**", '']
    if 'sks_slot' in first:
        lines.extend([f"Alokasi slot pilihan semester ini: **{first['sks_slot']} SKS**.", ''])
    lines.extend(['| Semester | Kode kurikulum | Mata kuliah | SKS |', '| --- | --- | --- | --- |'])
    lines.extend(f"| {row['semester']} | {_cell(row['kode_kurikulum'])} | {_cell(row['nama_mk'])} | "
                 f"{row['total_sks']} |" for row in rows)
    if 'sks_slot' in first:
        lines.extend(['', 'Daftar ini menunjukkan opsi yang tercatat di kurikulum, bukan verifikasi kelayakan KRS pribadi.'])
    return '\n'.join(lines)


def _elective_load_answer(rows):
    year = rows[0]['tahun']
    known, no_slot, unknown = [], [], []
    for row in rows:
        if row['jumlah_slot'] == 0:
            no_slot.append(row)
        elif row['jumlah_slot'] == 1 and 0 < row['jumlah_opsi_slot'] == row['opsi_memenuhi_slot']:
            known.append(row)
        else:
            unknown.append(row)

    def semesters(group):
        return ', '.join(str(row['semester']) for row in group)

    parts = []
    if known:
        parts.append(f'Dalam susunan reguler **Kurikulum {year}**, **1 mata kuliah pilihan** mengisi slot '
                     f'pilihan pada tiap semester berikut: **{semesters(known)}**. '
                     'Masing-masing semester tersebut memiliki satu slot, dan setiap opsi mengisi seluruh SKS slot itu.')
    if no_slot:
        parts.append(f'Tidak ada slot pilihan yang tercatat pada semester {semesters(no_slot)} '
                     f'dalam Kurikulum {year}.')
    if unknown:
        parts.append(f'Data Kurikulum {year} belum cukup untuk memastikan jumlah mata kuliah yang mengisi '
                     f'slot pilihan pada semester {semesters(unknown)}.')
    parts.append('Data ini tidak menentukan apakah KRS mengizinkan pengambilan mata kuliah tambahan di luar slot.')
    return '\n\n'.join(parts)


_ELECTIVE_LOAD_QUERY = '''MATCH (k:Kurikulum {tahun: $tahun})-[:MEMILIKI_SEMESTER]->(s:SemesterKurikulum)
WHERE $semester IS NULL OR s.nomor = $semester
OPTIONAL MATCH (s)-[:MEMILIKI_SLOT_PILIHAN]->(p:SlotPilihan)
OPTIONAL MATCH (p)-[:MENAWARKAN_OPSI]->(m:Matakuliah)
RETURN k.tahun AS tahun, s.nomor AS semester, count(DISTINCT p) AS jumlah_slot,
       collect(DISTINCT p.total_sks) AS sks_slot, count(DISTINCT m) AS jumlah_opsi_slot,
       count(DISTINCT CASE WHEN p.total_sks > 0 AND m.total_sks = p.total_sks THEN m END) AS opsi_memenuhi_slot
ORDER BY semester'''


def _cohort(rows):
    lines = []
    for row in rows:
        text = f"**{_cell(row['nama_mk'])}** diambil pada **semester {row['semester_efektif']}** oleh angkatan {row['angkatan']}."
        if row['catatan']:
            text += f" Di susunan reguler, mata kuliah ini tercantum di semester {row['semester_reguler']}."
        lines.append(text)
    return '\n\n'.join(lines)


def _prerequisites(rows):
    lines = []
    for row in rows:
        conditions = [_cell(name) for name in row['prasyarat']]
        if row['syarat_sks_min'] is not None:
            conditions.append(f"sudah menyelesaikan minimal **{row['syarat_sks_min']} SKS**")
        heading = f"**{_cell(row['nama_mk'])}** — Kurikulum {row['tahun']}"
        lines.append(heading + (':\n\n- ' + '\n- '.join(conditions) if conditions else ': tidak ada prasyarat tercatat.'))
    return '\n\n'.join(lines)


_COURSE_FILTER = '''WHERE m.tahun_kurikulum = $tahun AND (
       toLower(m.nama_mk) = $nama OR toLower(m.nama_kurikulum) = $nama OR toLower(m.nama_inggris_kurikulum) = $nama OR
       toLower(m.kode_kurikulum) = $nama OR toLower(m.kode_mk) = $nama OR
       replace(toLower(m.nama_kurikulum), 'praktek', 'praktik') = $nama)'''


def _elective_lookup(text, params):
    match = _ELECTIVE_LIST.fullmatch(text)
    if not match:
        return None

    scope = match[1]
    semester = None
    if match := _SEMESTER_FIRST.fullmatch(scope):
        semester, field = match.groups()
    else:
        if match := _SEMESTER_SUFFIX.search(scope):
            semester = match[1]
            scope = scope[:match.start()]
        field = re.sub(rf'^{_FIELD_PREFIX}', '', scope)

    if field is not None:
        alias = ' '.join(re.findall(r'\w+', field))
        canonical = next((name for name, aliases in _FIELDS.items() if alias in aliases), None)
        if canonical is None:
            return None
        params = {**params, 'bidang': canonical}

    if semester is not None:
        params = {**params, 'semester': int(semester)}
        if field is None:
            return '''MATCH (p:SlotPilihan {tahun: $tahun, semester: $semester})-[:MENAWARKAN_OPSI]->(m:Matakuliah)
RETURN p.tahun AS tahun, p.semester AS semester, p.total_sks AS sks_slot, m.kode_kurikulum AS kode_kurikulum,
       m.nama_kurikulum AS nama_mk, m.sks_teori AS sks_teori, m.sks_praktikum AS sks_praktikum
ORDER BY nama_mk''', params, _options
        return '''MATCH (p:SlotPilihan {tahun: $tahun, semester: $semester})-[:MENAWARKAN_OPSI]->
      (m:Matakuliah {tahun_kurikulum: $tahun, jenis_mk: 'Pilihan'})
WHERE toLower(m.bidang_pilihan) = $bidang
RETURN p.tahun AS tahun, p.semester AS semester, p.total_sks AS sks_slot, m.bidang_pilihan AS bidang_pilihan,
       m.kode_kurikulum AS kode_kurikulum, m.nama_kurikulum AS nama_mk, m.total_sks AS total_sks
ORDER BY nama_mk''', params, _field_options

    return '''MATCH (m:Matakuliah {tahun_kurikulum: $tahun, jenis_mk: 'Pilihan'})
WHERE toLower(m.bidang_pilihan) = $bidang
RETURN m.tahun_kurikulum AS tahun, m.bidang_pilihan AS bidang_pilihan, m.semester AS semester,
       m.kode_kurikulum AS kode_kurikulum, m.nama_kurikulum AS nama_mk, m.total_sks AS total_sks
ORDER BY semester, nama_mk''', params, _field_options


def curriculum_lookup(question, schema):
    if not any(node['label'] == 'Kurikulum' for node in schema['nodes']):
        return None
    text = ' '.join(question.lower().rstrip(' ?.!').split())
    year = re.search(r'\bkurikulum (?:tahun )?(\d{4})\b', text)
    params = {'tahun': int(year[1]) if year else 2025}
    if re.fullmatch(r'(?:berapa )?(?:total|jumlah) sks (?:untuk )?kurikulum(?: \d{4})?', text):
        return '''MATCH (k:Kurikulum {tahun: $tahun})
RETURN k.tahun AS tahun, k.total_sks AS total_sks, k.sks_teori AS sks_teori, k.sks_praktikum AS sks_praktikum,
       k.jumlah_wajib AS jumlah_wajib, k.jumlah_slot AS jumlah_slot, k.sks_slot_pilihan AS sks_slot_pilihan,
       k.jumlah_opsi AS jumlah_opsi''', params, _summary
    if electives := _elective_lookup(text, params):
        return electives
    if _ELECTIVE_LOAD.search(text):
        semesters = set(re.findall(r'\bsemester (?:ke[- ]?)?(\d+)\b', text))
        semester = int(next(iter(semesters))) if len(semesters) == 1 else None
        return _ELECTIVE_LOAD_QUERY, {**params, 'semester': semester}, _elective_load_answer
    if match := re.fullmatch(r'(?:kapan|semester berapa) angkatan (\d{4}) mengambil (?:mk |matkul |mata kuliah )?(.+)', text):
        params.update(angkatan=int(match[1]), nama=match[2])
        return f'''MATCH (m:Matakuliah)
{_COURSE_FILTER}
RETURN m.nama_kurikulum AS nama_mk, $angkatan AS angkatan, m.semester AS semester_reguler,
       CASE WHEN m.angkatan_khusus = $angkatan THEN m.semester_khusus ELSE m.semester END AS semester_efektif,
       CASE WHEN m.angkatan_khusus = $angkatan THEN m.catatan_kurikulum END AS catatan
ORDER BY nama_mk''', params, _cohort
    if match := re.fullmatch(r'(?:apa(?: saja)? )?prasyarat (?:untuk )?(?:mk |matkul |mata kuliah )?(.+?)(?: (?:di )?kurikulum(?: \d{4})?)?', text):
        params['nama'] = match[1]
        return f'''MATCH (m:Matakuliah)
{_COURSE_FILTER}
OPTIONAL MATCH (m)-[:MEMBUTUHKAN_PRASYARAT]->(p:Matakuliah)
RETURN m.tahun_kurikulum AS tahun, m.nama_kurikulum AS nama_mk, collect(DISTINCT coalesce(p.nama_kurikulum, p.nama_mk)) AS prasyarat,
       m.syarat_sks_min AS syarat_sks_min
ORDER BY nama_mk''', params, _prerequisites
    return None


def run_curriculum_lookup(lookup):
    query, params, format_answer = lookup
    rows = read_db(query, params)
    cypher = re.sub(r'\$(\w+)', lambda match: json.dumps(params[match[1]], ensure_ascii=False), query)
    return cypher, rows, format_answer(rows) if rows else 'Tidak ada data kurikulum yang cocok.'