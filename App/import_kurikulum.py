"""Validate and import a curriculum workbook without replacing the course catalog."""
import argparse
import hashlib
import re
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from neo4j import unit_of_work
from openpyxl import load_workbook

from core import DB, QUERY_TIMEOUT, get_driver, read_db


_CATALOG = '''MATCH (m:Matakuliah)
RETURN m.kode_mk AS kode, m.nama_mk AS nama, m.semester AS semester,
       m.jenis_mk AS jenis, m.sks_teori AS teori, m.sks_praktikum AS praktikum,
       m.syarat_sks_min AS minimum, m.tahun_kurikulum AS tahun'''
_ALIASES = {
    'capstone project': 'proyek capstone',
    'grafika komputer': 'grafik komputer',
    'sistem komunikasi telekomunikasi data': 'komunikasi data sistem telekomunikasi',
    'pemrograman berbasis komponen': 'pemograman berbasis komponen',
}


def _name_key(name):
    numerals = {'i': '1', 'ii': '2', 'iii': '3'}
    return ' '.join(numerals.get(word, word) for word in re.findall(r'\w+', name.casefold()) if word != 'dan')


def _credits(theory, practice, row):
    if any(type(value) is not int or value < 0 for value in (theory, practice)) or theory + practice == 0:
        raise ValueError(f'Baris {row}: nilai SKS T/P tidak sah.')
    return {'sks_teori': theory, 'sks_praktikum': practice, 'total_sks': theory + practice}


def _legend(raw, sheet):
    labels = [sheet[f'C{row}'].value for row in range(127, 133)]
    with ZipFile(BytesIO(raw)) as archive:
        drawing = ElementTree.fromstring(archive.read('xl/drawings/drawing1.xml'))
    for anchor in drawing.findall('{*}twoCellAnchor'):
        if anchor.findtext('{*}from/{*}row') != '126' or anchor.findtext('{*}from/{*}col') != '1':
            continue
        group = anchor.find('{*}grpSp')
        height = int(group.find('{*}grpSpPr/{*}xfrm/{*}chExt').get('cy'))
        colors = {2: None}
        for shape in group.findall('{*}sp/{*}spPr'):
            transform = shape.find('{*}xfrm')
            if int(transform.find('{*}ext').get('cy')) > height / 3:
                continue  # The outline shape spans the whole legend, not one swatch.
            color = shape.find('{*}solidFill/{*}srgbClr')
            if color is None:
                raise ValueError('Legenda warna kurikulum tidak memakai warna RGB.')
            band = round(int(transform.find('{*}off').get('y')) * len(labels) / height)
            if band in colors:
                raise ValueError('Legenda warna kurikulum tumpang tindih.')
            colors[band] = '#' + color.get('val').upper()
        if set(colors) == set(range(len(labels))) and len(set(colors.values())) == len(labels) and all(labels):
            return {colors[band]: label for band, label in enumerate(labels)}
    raise ValueError('Legenda warna pada gambar workbook tidak dapat dipetakan ke kategori.')


def load_curriculum(path):
    raw = path.read_bytes()
    book = load_workbook(BytesIO(raw), data_only=True)
    try:
        sheet = book['Sheet1']
        legend = _legend(raw, sheet)
        title = str(sheet['A2'].value).strip()
        match = re.fullmatch(r'KURIKULUM (\d{4})', title, re.I)
        if not match:
            raise ValueError('Judul KURIKULUM <tahun> tidak ditemukan di Sheet1!A2.')
        curriculum = {
            'tahun': int(match[1]), 'name': title.title(), 'sumber': path.name,
            'sheet': sheet.title, 'sha256': hashlib.sha256(raw).hexdigest(),
        }
        courses, slots, subtotals, semester, categories = [], [], {}, None, []
        elective = False
        elective_totals = None
        for row, cells in enumerate(sheet.iter_rows(max_col=7), 1):
            a, code, name, theory, practice, prereq, note = (cell.value for cell in cells)
            if heading := re.fullmatch(r'Semester ([1-8])', str(a), re.I):
                semester = int(heading[1])
                elective = False
            elif a == 'MATA KULIAH PILIHAN':
                elective = True
            elif not elective and semester is not None and name == 'Sub Total SKS':
                subtotals[semester] = theory
            elif elective and name == 'Jumlah SKS':
                elective_totals = (theory, practice)
            elif type(a) is int:
                item = _credits(theory, practice, row)
                item.update(baris_sumber=row, semester=a if elective else semester, name=str(name).strip())
                if not item['semester'] or not 1 <= item['semester'] <= 8 or not name:
                    raise ValueError(f'Baris {row}: nama atau semester tidak sah.')
                if code is None and not elective and name == 'Mata Kuliah Pilihan':
                    slots.append(item)
                    continue
                if not re.fullmatch(r'[A-Z]+\d+', str(code).strip().upper()):
                    raise ValueError(f'Baris {row}: kode mata kuliah tidak sah: {code!r}.')
                names = [part.strip() for part in name.split('/', 1)]
                item.update(kode_kurikulum=code.strip().upper(), nama_mk=names[0],
                            nama_inggris=names[1] if len(names) > 1 else None,
                            jenis_mk='Pilihan' if elective else 'Wajib',
                            prasyarat_teks=prereq, catatan=note)
                item['name'] = names[0]
                fill = cells[2].fill
                if fill.patternType == 'solid' and fill.fgColor.type == 'rgb':
                    item['warna_sumber'] = '#' + fill.fgColor.rgb[-6:]
                color = item.get('warna_sumber')
                category = legend.get(None if color == '#FFFFFF' else color)
                if not category or (elective and not category.startswith('MK Pilihan ')):
                    raise ValueError(f'Baris {row}: warna tidak sesuai legenda kategori.')
                if elective or not category.startswith('MK Pilihan '):
                    item['kategori_kurikulum'] = category
                if elective:
                    item['bidang_pilihan'] = category.removeprefix('MK Pilihan ')
                if note and (rule := re.fullmatch(r'Khusus mahasiswa angkatan (\d{4}) mengambil di semester ([1-8])', note.strip(), re.I)):
                    item.update(angkatan_khusus=int(rule[1]), semester_khusus=int(rule[2]))
                courses.append(item)
            elif all(value is None for value in (a, code, theory, practice, prereq, note)) and isinstance(name, str) and row > 125:
                categories.append(name.strip())
        if not courses or len({r['kode_kurikulum'] for r in courses}) != len(courses):
            raise ValueError('Daftar mata kuliah kosong atau mengandung kode kurikulum ganda.')
        slots_by_semester = Counter(r['semester'] for r in slots)
        if any(count != 1 for count in slots_by_semester.values()):
            raise ValueError('Ada lebih dari satu slot pilihan dalam semester yang sama.')
        semesters = []
        required = [r for r in courses if r['jenis_mk'] == 'Wajib']
        options = [r for r in courses if r['jenis_mk'] == 'Pilihan']
        if {r['semester'] for r in options} != set(slots_by_semester):
            raise ValueError('Semester opsi dan slot mata kuliah pilihan tidak sesuai.')
        for number in range(1, 9):
            items = [r for r in required + slots if r['semester'] == number]
            theory, practice = (sum(r[key] for r in items) for key in ('sks_teori', 'sks_praktikum'))
            if theory + practice != subtotals.get(number):
                raise ValueError(f'Subtotal semester {number} tidak sesuai rincian SKS.')
            semesters.append({'nomor': number, 'name': f'Semester {number}',
                              'sks_teori': theory, 'sks_praktikum': practice, 'total_sks': theory + practice})
        totals = {key: sum(r[key] for r in semesters) for key in ('sks_teori', 'sks_praktikum', 'total_sks')}
        if tuple(totals.values()) != tuple(sheet[cell].value for cell in ('D124', 'E124', 'D125')):
            raise ValueError('Total SKS kurikulum tidak sama dengan rincian semester dan slot.')
        if elective_totals != tuple(sum(r[key] for r in options) for key in ('sks_teori', 'sks_praktikum')):
            raise ValueError('Total SKS daftar opsi pilihan tidak sesuai.')
        curriculum.update(totals, jumlah_wajib=len(required), jumlah_opsi=len(options), jumlah_slot=len(slots),
                          sks_slot_pilihan=sum(r['total_sks'] for r in slots),
                          sks_katalog_pilihan=sum(r['total_sks'] for r in options), kategori_sumber=categories)
        return {'curriculum': curriculum, 'courses': courses, 'semesters': semesters, 'slots': slots}
    finally:
        book.close()


def resolve_catalog(data, catalog):
    by_code = {row['kode']: row for row in catalog}
    by_name = {}
    for row in catalog:
        by_name.setdefault(_name_key(row['nama']), []).append(row)
    resolved = []
    for course in data['courses']:
        key = _name_key(course['nama_mk'])
        candidates = by_name.get(_ALIASES.get(key, key), [])
        if len(candidates) != 1:
            raise ValueError(f"Baris {course['baris_sumber']}: {course['nama_mk']} tidak punya satu padanan unik di Neo4j.")
        db_course = candidates[0]
        code_match = by_code.get(course['kode_kurikulum'])
        if code_match and code_match['kode'] != db_course['kode']:
            raise ValueError(f"Kode {course['kode_kurikulum']} bertentangan dengan nama {course['nama_mk']}.")
        if db_course.get('tahun') not in (None, data['curriculum']['tahun']):
            raise ValueError(f"{db_course['kode']} sudah berisi metadata kurikulum tahun lain.")
        if (course['sks_teori'], course['sks_praktikum'], course['jenis_mk']) != (
            db_course['teori'], db_course['praktikum'], db_course['jenis'],
        ) or db_course['semester'] not in (None, course['semester']):
            raise ValueError(f"Metadata bertentangan untuk {course['nama_mk']} ({db_course['kode']}).")
        resolved.append({**course, 'kode_neo4j': db_course['kode']})
    if len({row['kode_neo4j'] for row in resolved}) != len(resolved):
        raise ValueError('Lebih dari satu entri workbook mengarah ke mata kuliah yang sama.')
    by_course_name = {_name_key(r['nama_mk']): r['kode_kurikulum'] for r in resolved}
    canonical = {r['kode_kurikulum']: r['kode_neo4j'] for r in resolved}
    prerequisites = []
    for row in resolved:
        for text in (row['prasyarat_teks'] or '').split(','):
            text = text.strip()
            if text in ('', '-'):
                continue
            if minimum := re.fullmatch(r'Min(?:imal|\.)\s+sudah menyelesaikan (\d+)\s+SKS', text, re.I):
                row['syarat_sks_min'] = int(minimum[1])
                continue
            name = 'grafik komputer' if _name_key(text) == 'grafika komputer' else _name_key(text)
            if name not in by_course_name or by_course_name[name] == row['kode_kurikulum']:
                raise ValueError(f"Baris {row['baris_sumber']}: prasyarat tidak dapat ditautkan: {text}.")
            prerequisites.append({'course': row['kode_neo4j'], 'prereq': canonical[by_course_name[name]]})
        if by_code[row['kode_neo4j']].get('minimum') not in (None, row.get('syarat_sks_min')):
            raise ValueError(f"Syarat minimum SKS berbeda untuk {row['nama_mk']}.")
    return {**data, 'courses': resolved, 'prerequisites': prerequisites}


@unit_of_work(timeout=QUERY_TIMEOUT)
def write_curriculum(tx, data):
    payload = resolve_catalog(data, [r.data() for r in tx.run(_CATALOG)])
    year = payload['curriculum']['tahun']
    existing = tx.run('''MERGE (k:Kurikulum {tahun: $tahun})
ON CREATE SET k = $metadata
RETURN k.sha256 AS sha256''', tahun=year, metadata=payload['curriculum']).single(strict=True)
    if existing['sha256'] != payload['curriculum']['sha256']:
        raise ValueError(f'Kurikulum {year} sudah diimpor dari file yang berbeda. Jangan timpa tanpa meninjau revisi.')
    tx.run('''MATCH (k:Kurikulum {tahun: $tahun}) UNWIND $rows AS row
MERGE (s:SemesterKurikulum {tahun: $tahun, nomor: row.nomor})
SET s = row, s.tahun = $tahun
MERGE (k)-[:MEMILIKI_SEMESTER]->(s)''', tahun=year, rows=payload['semesters']).consume()
    migrated = tx.run('''UNWIND $rows AS row
MATCH (s:SemesterKurikulum {tahun: $tahun, nomor: row.semester})
MATCH (m:Matakuliah {kode_mk: row.kode_neo4j})
SET m.tahun_kurikulum = $tahun, m.kode_kurikulum = row.kode_kurikulum,
    m.nama_kurikulum = row.nama_mk, m.nama_inggris_kurikulum = row.nama_inggris,
    m.semester = coalesce(m.semester, row.semester),
    m.kategori_kurikulum = row.kategori_kurikulum, m.bidang_pilihan = row.bidang_pilihan,
    m.angkatan_khusus = row.angkatan_khusus, m.semester_khusus = row.semester_khusus,
    m.catatan_kurikulum = row.catatan, m.prasyarat_teks_kurikulum = row.prasyarat_teks,
    m.syarat_sks_min = coalesce(m.syarat_sks_min, row.syarat_sks_min),
    m.baris_sumber_kurikulum = row.baris_sumber, m.warna_sumber_kurikulum = row.warna_sumber
MERGE (s)-[:MEMUAT_MK]->(m)
RETURN count(*) AS n''', tahun=year, rows=payload['courses']).single(strict=True)['n']
    if migrated != len(payload['courses']):
        raise ValueError('Tidak semua mata kuliah tertaut ke semester kurikulum.')
    tx.run('''UNWIND $rows AS row
MATCH (s:SemesterKurikulum {tahun: $tahun, nomor: row.semester})
MERGE (p:SlotPilihan {tahun: $tahun, semester: row.semester})
SET p = row, p.tahun = $tahun
MERGE (s)-[:MEMILIKI_SLOT_PILIHAN]->(p)
WITH s, p
MATCH (s)-[:MEMUAT_MK]->(m:Matakuliah {jenis_mk: 'Pilihan'})
MERGE (p)-[:MENAWARKAN_OPSI]->(m)''', tahun=year, rows=payload['slots']).consume()
    courses = [row['kode_neo4j'] for row in payload['courses']]
    actual = {(r['course'], r['prereq']) for r in tx.run('''
MATCH (m:Matakuliah)-[:MEMBUTUHKAN_PRASYARAT]->(p:Matakuliah)
WHERE m.kode_mk IN $courses
RETURN m.kode_mk AS course, p.kode_mk AS prereq''', courses=courses)}
    expected = {(r['course'], r['prereq']) for r in payload['prerequisites']}
    if actual - expected:
        raise ValueError('Relasi prasyarat yang sudah ada berbeda dari workbook; impor dibatalkan.')
    tx.run('''UNWIND $rows AS row
MATCH (m:Matakuliah {kode_mk: row.course}), (p:Matakuliah {kode_mk: row.prereq})
MERGE (m)-[:MEMBUTUHKAN_PRASYARAT]->(p)''', rows=payload['prerequisites']).consume()
    _remove_legacy_entries(tx, payload)
    return payload


def _remove_legacy_entries(tx, payload):
    year = payload['curriculum']['tahun']
    if not tx.run('MATCH (e:EntriKurikulum {tahun: $tahun}) RETURN count(e) AS n',
                  tahun=year).single(strict=True)['n']:
        return
    entries = {row['kode_neo4j']: row for row in payload['courses']}
    legacy = list(tx.run('''MATCH (e:EntriKurikulum {tahun: $tahun})
RETURN labels(e) AS labels, properties(e) AS props''', tahun=year))
    for record in legacy:
        props = record['props']
        row = entries.pop(props['kode_neo4j'], None)
        if record['labels'] != ['EntriKurikulum'] or row is None or any(
            value != row.get(key) for key, value in props.items() if key != 'tahun'
        ):
            raise ValueError('Entri lama tidak cocok dengan workbook; migrasi dibatalkan.')
    if entries:
        raise ValueError('Entri lama tidak lengkap; migrasi dibatalkan.')
    for query in (
        'MATCH (s:SemesterKurikulum {tahun: $tahun})-[r:MEMUAT_MK]->(e:EntriKurikulum {tahun: $tahun}) WHERE s.nomor = e.semester',
        '''MATCH (s:SlotPilihan {tahun: $tahun})-[r:MENAWARKAN_OPSI]->(e:EntriKurikulum {tahun: $tahun})
WHERE s.semester = e.semester AND e.jenis_mk = 'Pilihan' ''',
        'MATCH (e:EntriKurikulum {tahun: $tahun})-[r:MERUJUK_MK]->(m:Matakuliah) WHERE e.kode_neo4j = m.kode_mk',
        '''MATCH (e:EntriKurikulum {tahun: $tahun})-[r:PRASYARAT_KURIKULUM]->(p:EntriKurikulum {tahun: $tahun})
WHERE any(row IN $prerequisites WHERE row.course = e.kode_neo4j AND row.prereq = p.kode_neo4j)''',
    ):
        tx.run(query + ' AND size(keys(r)) = 0 DELETE r', tahun=year, prerequisites=payload['prerequisites']).consume()
    tx.run('MATCH (e:EntriKurikulum {tahun: $tahun}) DELETE e', tahun=year).consume()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path, help='Path ke workbook yang sudah direvisi')
    parser.add_argument('--apply', action='store_true', help='Tulis ke Neo4j; default hanya validasi')
    args = parser.parse_args()
    data = load_curriculum(args.workbook.resolve())
    driver = get_driver()
    try:
        payload = resolve_catalog(data, read_db(_CATALOG, max_rows=10000))
        meta = payload['curriculum']
        print(f"{DB}: {meta['name']}, {len(payload['courses'])} mata kuliah, {len(payload['prerequisites'])} prasyarat, "
              f"{meta['jumlah_slot']} slot pilihan, {meta['total_sks']} SKS.")
        for row in payload['courses']:
            if row['kode_kurikulum'] != row['kode_neo4j']:
                print(f"{row['kode_kurikulum']} -> {row['kode_neo4j']} | {row['nama_mk']}")
        if args.apply:
            with driver.session(database=DB) as session:
                session.run('''CREATE CONSTRAINT unique_kurikulum_tahun IF NOT EXISTS
FOR (k:Kurikulum) REQUIRE k.tahun IS UNIQUE''').consume()
                session.execute_write(write_curriculum, data)
            print('Impor selesai.')
        else:
            print('Validasi saja; tidak ada perubahan di database.')
    finally:
        driver.close()


if __name__ == '__main__':
    main()