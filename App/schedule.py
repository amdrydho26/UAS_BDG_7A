"""Resolve direct schedule questions against Neo4j."""
import json
import re
from dataclasses import dataclass

from neo4j.exceptions import ClientError

from core import MAX_ROWS, PublicError, read_db


_SCHEDULE_INTENT = re.compile(
    r'(?:(?:kapan\s+)?jadwal|kapan(?=\s+(?:praktikum|teori)\b))'
    r'(?:\s+(?P<meeting_type>praktikum|teori))?\s+(?P<target>.+?)'
    r'(?:\s+kapan)?[?.!]*',
    re.IGNORECASE,
)
_CLASS_FIRST = re.compile(
    r'kelas\s+(?P<section>\d{1,2}\s*[a-z])\s+(?:untuk\s+)?(?P<course>.+)',
    re.IGNORECASE,
)
_CLASS_LAST = re.compile(
    r'(?P<course>.+?)\s+(?:untuk\s+)?kelas\s+(?P<section>\d{1,2}\s*[a-z])',
    re.IGNORECASE,
)
_SECTION = r'kelas\s+(?P<section>\d{1,2}\s*[a-z])'
_DAY = r"(?:hari\s+)?(?P<day>senin|selasa|rabu|kamis|jum['’]?at|sabtu|minggu)"
_SECTION_FIRST = re.compile(rf'(?:untuk\s+)?{_SECTION}(?:\s+(?:pada\s+)?{_DAY})?', re.IGNORECASE)
_DAY_FIRST = re.compile(rf'(?:pada\s+)?{_DAY}\s+(?:untuk\s+)?{_SECTION}', re.IGNORECASE)
_COURSE_WORD_ALIASES = {'immersive': 'imersif'}

_EXACT_COURSE_QUERY = '''MATCH (m:Matakuliah)
WHERE m.kode_mk = $code OR toLower(m.nama_mk) = $name
RETURN m.kode_mk AS kode_mk, m.nama_mk AS nama_mk
ORDER BY m.kode_mk LIMIT 6'''

_CURRICULUM_COURSE_QUERY = '''MATCH (m:Matakuliah)
WHERE m.kode_kurikulum = $code OR toLower(m.nama_kurikulum) = $name OR toLower(m.nama_inggris_kurikulum) = $name
RETURN m.kode_mk AS kode_mk, m.nama_mk AS nama_mk
ORDER BY m.kode_mk LIMIT 6'''

_FULLTEXT_COURSE_QUERY = '''CALL db.index.fulltext.queryNodes('matakuliahIndex', $search)
YIELD node, score
WHERE node.kode_mk IS NOT NULL AND node.nama_mk IS NOT NULL
RETURN node.kode_mk AS kode_mk, node.nama_mk AS nama_mk
ORDER BY score DESC, kode_mk LIMIT 12'''

_SCHEDULE_QUERY = '''MATCH (j:Jadwal)-[:BAGIAN_DARI]->(m:Matakuliah), (j)-[:UNTUK_KELAS]->(k:Kelas)
WHERE {filters}
OPTIONAL MATCH (j)-[:BERLANGSUNG_DI]->(r:Ruangan)
OPTIONAL MATCH (d:Dosen)-[:MENGAMPU]->(j)
RETURN DISTINCT j.jadwal_id AS jadwal_id, m.kode_mk AS kode_mk, m.nama_mk AS nama_mk,
       k.nama_kelas AS kelas, j.hari AS hari, j.jam_mulai AS jam_mulai,
       j.jam_selesai AS jam_selesai, j.tipe_pertemuan AS tipe_pertemuan,
       r.kode_ruangan AS ruangan, r.gedung AS gedung, d.nama_dosen AS dosen
ORDER BY CASE hari WHEN 'Senin' THEN 1 WHEN 'Selasa' THEN 2 WHEN 'Rabu' THEN 3
                   WHEN 'Kamis' THEN 4 WHEN 'Jumat' THEN 5 WHEN 'Sabtu' THEN 6
                   WHEN 'Minggu' THEN 7 ELSE 8 END, jam_mulai, jadwal_id, dosen, ruangan'''


def _words(text: str) -> list[str]:
    return re.findall(r'[^\W_]+', text.casefold())


@dataclass
class ScheduleLookup:
    section: str | None
    meeting_type: str | None
    course: dict | None
    candidates: list[dict]


@dataclass(frozen=True)
class ScheduleFilters:
    section: str | None
    meeting_type: str | None
    course: dict | None = None
    day: str | None = None


def _fuzzy_edits(word: str) -> int:
    if not word.isalpha() or len(word) < 5 or re.fullmatch(r'[ivxlcdm]+', word):
        return 0
    return 1 if len(word) < 7 else 2


def _edit_distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    two_back = previous
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (left != right))
            if i > 1 and j > 1 and left == b[j - 2] and right == a[i - 2]:
                cost = min(cost, two_back[j - 2] + 1)
            current.append(cost)
        two_back, previous = previous, current
    return previous[-1]


def _similar_name(asked: list[str], official: list[str]) -> bool:
    return len(asked) == len(official) and all(
        a == b or _COURSE_WORD_ALIASES.get(a) == b
        or min(_fuzzy_edits(a), _fuzzy_edits(b)) >= _edit_distance(a, b)
        for a, b in zip(asked, official)
    )


def _search_term(word: str) -> str:
    edits = _fuzzy_edits(word)
    term = f'{word}~{edits}' if edits else f'"{word}"'
    alias = _COURSE_WORD_ALIASES.get(word)
    return f'({term} OR "{alias}")' if alias else term


def _fulltext_courses(asked: list[str]) -> list[dict]:
    search = ' AND '.join(map(_search_term, asked))
    try:
        return read_db(_FULLTEXT_COURSE_QUERY, {'search': search}, max_rows=12)
    except ClientError as exc:
        if exc.code == 'Neo.ClientError.Procedure.ProcedureCallFailed' and (
            'no such fulltext schema index' in exc.message.lower() or 'not online' in exc.message.lower()
        ):
            raise PublicError(
                'Indeks nama mata kuliah belum siap. Pastikan matakuliahIndex berstatus ONLINE di Neo4j.', 503,
            ) from exc
        raise


def _match_schedule_intent(question: str, schema: dict) -> re.Match[str] | None:
    match = _SCHEDULE_INTENT.fullmatch(' '.join(question.split()))
    if not match or not {'BAGIAN_DARI', 'UNTUK_KELAS'} <= {rel['type'] for rel in schema['relationships']}:
        return None
    return match


def resolve_class_schedule(question: str, schema: dict) -> ScheduleFilters | None:
    match = _match_schedule_intent(question, schema)
    if not match:
        return None
    target = re.sub(r'^(?:mata\s+kuliah|matkul|kuliah)\s+', '', match['target'], flags=re.I)
    section_day = _SECTION_FIRST.fullmatch(target) or _DAY_FIRST.fullmatch(target)
    if not section_day:
        return None
    day = section_day['day']
    return ScheduleFilters(
        section=section_day['section'].replace(' ', '').upper(),
        meeting_type=match['meeting_type'].lower() if match['meeting_type'] else None,
        day=day.replace("'", '').replace('’', '').capitalize() if day else None,
    )


def resolve_schedule_course(question: str, schema: dict) -> ScheduleLookup | None:
    match = _match_schedule_intent(question, schema)
    if not match:
        return None
    target = match['target']
    class_match = _CLASS_FIRST.fullmatch(target) or _CLASS_LAST.fullmatch(target)
    name = class_match['course'] if class_match else target
    name = re.sub(r'^(?:mata\s+kuliah|matkul|kuliah)\s+', '', name, flags=re.I)
    if re.search(r'\b(?:kelas\b|hari\s+(?:ini|senin|selasa|rabu|kamis|jumat|sabtu|minggu)\b|jam\s+\d)', name, re.I):
        return None
    if (name.casefold() in {'kuliah', 'mata kuliah', 'matkul', 'praktikum', 'teori', 'besok'}
            or re.match(r'(?:dosen|ruangan?|semester|semua)\b', name, re.I)):
        return None
    section = class_match['section'].replace(' ', '').upper() if class_match else None
    meeting_type = match['meeting_type'].lower() if match['meeting_type'] else None
    exact = read_db(_EXACT_COURSE_QUERY, {'code': name.upper(), 'name': name.lower()}, max_rows=6)
    code = next((row for row in exact if row['kode_mk'] == name.upper()), None)
    if code or exact:
        return ScheduleLookup(section, meeting_type, code or (exact[0] if len(exact) == 1 else None), exact)

    if any('kode_kurikulum' in node.get('properties', {}) for node in schema['nodes'] if node['label'] == 'Matakuliah'):
        exact = read_db(_CURRICULUM_COURSE_QUERY, {'code': name.upper(), 'name': name.lower()}, max_rows=6)
        if exact:
            return ScheduleLookup(section, meeting_type, exact[0] if len(exact) == 1 else None, exact)

    asked = _words(name)
    if not asked or re.fullmatch(r'[a-z]+\d+[a-z0-9]*', name, re.IGNORECASE):
        return ScheduleLookup(section, meeting_type, None, [])

    candidates = _fulltext_courses(asked)
    normalized = [row for row in candidates if asked == _words(row['nama_mk'])]
    similar = [row for row in candidates if _similar_name(asked, _words(row['nama_mk']))]
    matches = normalized or similar
    if len(matches) == 1 and (normalized or len(candidates) < 12):
        return ScheduleLookup(section, meeting_type, matches[0], matches)
    return ScheduleLookup(section, meeting_type, None, matches or candidates)


def _schedule_statement(criteria: ScheduleFilters) -> tuple[str, dict]:
    filters = []
    params = {}
    if criteria.course is not None:
        filters.append('m.kode_mk = $kode_mk')
        params['kode_mk'] = criteria.course['kode_mk']
    if criteria.section is not None:
        filters.append('k.nama_kelas = $kelas')
        params['kelas'] = criteria.section
    if criteria.day is not None:
        filters.append('j.hari = $hari')
        params['hari'] = criteria.day
    if criteria.meeting_type is not None:
        filters.append('toLower(j.tipe_pertemuan) = $tipe_pertemuan')
        params['tipe_pertemuan'] = criteria.meeting_type
    return _SCHEDULE_QUERY.format(filters=' AND '.join(filters)), params


def schedule_query(criteria: ScheduleFilters) -> str:
    """Render a standalone query for the Cypher panel and NeoVis (no parameters there)."""
    query, params = _schedule_statement(criteria)
    return re.sub(r'\$(\w+)', lambda match: json.dumps(params[match[1]], ensure_ascii=False), query)


def read_schedule(criteria: ScheduleFilters) -> list[dict]:
    return read_db(*_schedule_statement(criteria))


def _cell(value) -> str:
    text = ' '.join(str(value or '—').split())
    return re.sub(r'([\\|`*_\[\]<>])', r'\\\1', text)


def format_course_choices(lookup: ScheduleLookup) -> str:
    if not lookup.candidates:
        return 'Nama mata kuliahnya belum ditemukan. Coba kirim ulang dengan nama lengkap atau kode resmi.'

    class_context = f' untuk kelas **{lookup.section}**' if lookup.section else ''
    prompt = (f'Mata kuliah mana yang dimaksud{class_context}?'
              if len(lookup.candidates) > 1 else 'Apakah ini mata kuliah yang dimaksud?')
    lines = [prompt, '']
    for course in lookup.candidates[:5]:
        lines.append(f"- {_cell(course['nama_mk'])} (`{_cell(course['kode_mk'])}`)")
    code = _cell(lookup.candidates[0]['kode_mk'])
    example = ' '.join(filter(None, ('jadwal', lookup.meeting_type, code)))
    if lookup.section:
        example += f' kelas {lookup.section}'
    lines.extend(('', f'Kirim ulang dengan kode yang sesuai, misalnya `{example}`.'))
    return '\n'.join(lines)


def format_schedule(criteria: ScheduleFilters, rows: list[dict]) -> str:
    course = criteria.course
    title_parts = []
    if course:
        title_parts.append(f"{_cell(course['nama_mk'])} ({_cell(course['kode_mk'])})")
    if criteria.section:
        title_parts.append(f'kelas {criteria.section}')
    if criteria.day:
        title_parts.append(f'hari {criteria.day}')
    title = ' '.join(title_parts)
    meeting_type = criteria.meeting_type
    schedule = f'jadwal {meeting_type}' if meeting_type else 'jadwal'
    if not rows:
        return f'Neo4j tidak mengembalikan {schedule} untuk **{title}**.'

    first_column = 'Kelas' if course else 'Mata kuliah'
    first_key = 'kelas' if course else 'nama_mk'
    lines = [f'{schedule.capitalize()} **{title}**:', '',
             f'| {first_column} | Jenis | Hari | Jam | Ruangan | Dosen |',
             '| --- | --- | --- | --- | --- | --- |']
    for row in rows:
        room = _cell(row['ruangan'])
        if row['gedung']:
            room += f" ({_cell(row['gedung'])})"
        time = f"{_cell(row['jam_mulai'])}–{_cell(row['jam_selesai'])}"
        cells = (_cell(row[first_key]), _cell(row['tipe_pertemuan']), _cell(row['hari']), time, room, _cell(row['dosen']))
        lines.append('| ' + ' | '.join(cells) + ' |')
    if len(rows) >= MAX_ROWS:
        lines.extend(('', f'Maksimal {MAX_ROWS} hasil ditampilkan.'))
    return '\n'.join(lines)