"""Extract structured RPS data and fastembed vector chunks from RPS/*.html."""
from __future__ import annotations

import csv
import hashlib
import os
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parent.parent
RPS_DIR = ROOT / "RPS"
OUT_DIR = ROOT / "Data" / "csv"

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Map course name -> actual kode_mk stored in Neo4j (from Jadwal / Kurikulum 2025)
KODE_MK_OVERRIDE = {
    "SAINS DATA": "STI2544135",
}


class _TableExtractor(HTMLParser):
    """Extract top-level HTML tables into lists of rows and cells."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._depth = 0
        self._skip = 0
        self._cur_table: list[list[str]] = []
        self._cur_row: list[str] | None = None
        self._cur_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "table":
            if self._depth == 0:
                self._cur_table = []
            self._depth += 1
        elif tag == "tr" and self._depth == 1:
            self._cur_row = []
        elif tag in ("td", "th") and self._depth == 1 and self._cur_row is not None:
            self._cur_cell = []
        elif tag == "br" and self._cur_cell is not None:
            self._cur_cell.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip > 0:
            self._skip -= 1
        elif tag == "table" and self._depth > 0:
            self._depth -= 1
            if self._depth == 0:
                self.tables.append(self._cur_table)
        elif tag == "tr" and self._depth == 1 and self._cur_row is not None:
            self._cur_table.append(self._cur_row)
            self._cur_row = None
        elif tag in ("td", "th") and self._depth == 1 and self._cur_cell is not None:
            self._cur_row.append(_norm_space("".join(self._cur_cell)))
            self._cur_cell = None

    def handle_data(self, data: str) -> None:
        if self._skip == 0 and self._cur_cell is not None:
            self._cur_cell.append(data)


def _norm_space(text: str) -> str:
    return " ".join(str(text or "").replace("\r", " ").replace("\n", " ").split())


def _clean_html_lines(fragment: str) -> list[str]:
    text = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|li|tr|div)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def _short_label(text: str, limit: int = 52) -> str:
    cleaned = _norm_space(text).lstrip("●•- ").strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3].rstrip() + "..."


def _parse_pustaka_lines(lines: list[str]) -> list[tuple[str, str]]:
    """Group Utama/Pendukung lines into clean (jenis, referensi) tuples."""
    items: list[tuple[str, str]] = []
    current_jenis = "Utama"
    buf: list[str] = []

    def flush_buf() -> None:
        if buf:
            joined = " — ".join(buf) if len(buf) > 1 else buf[0]
            items.append((current_jenis, _norm_space(joined)))
            buf.clear()

    for line in lines:
        low = line.lower().rstrip(":")
        if low == "utama":
            flush_buf()
            current_jenis = "Utama"
            continue
        if low == "pendukung":
            flush_buf()
            current_jenis = "Pendukung"
            continue

        cleaned_line = re.sub(r"^\d+\.\s+", "", line).strip()
        # Only merge wrapped sub-lines belonging to a GraphAcademy list or a standalone URL continuation
        if buf and (
            ("neo4j graphacademy" in buf[0].lower() and "https://" not in buf[-1].lower())
            or cleaned_line.lower().startswith(("http://", "https://"))
        ):
            buf.append(cleaned_line)
            if "https://" in cleaned_line.lower():
                flush_buf()
        else:
            flush_buf()
            buf.append(cleaned_line)

    flush_buf()
    return [(j, ref) for j, ref in items if ref]


def _chunk_text(prefix: str, body: str, max_chars: int = 440) -> list[str]:
    """Split long text into sentence-bounded chunks under the 128-token embedding limit."""
    body = _norm_space(body)
    if not body:
        return []
    budget = max(120, max_chars - len(prefix) - 2)
    if len(body) <= budget:
        return [f"{prefix} {body}"]

    sentences = re.split(r"(?<=[.;])\s+", body)
    chunks: list[str] = []
    cur = ""
    for sent in sentences:
        if len(cur) + len(sent) + 1 <= budget:
            cur = f"{cur} {sent}".strip()
        else:
            if cur:
                chunks.append(f"{prefix} {cur}")
            if len(sent) <= budget:
                cur = sent
            else:
                # Word-level fallback split for very long single sentences
                words = sent.split()
                part = ""
                for w in words:
                    if len(part) + len(w) + 1 <= budget:
                        part = f"{part} {w}".strip()
                    else:
                        if part:
                            chunks.append(f"{prefix} {part}")
                        part = w
                cur = part
    if cur:
        chunks.append(f"{prefix} {cur}")
    return chunks


def parse_rps_file(fp: Path) -> dict:
    """Parse one OBE RPS HTML file into structured metadata, CPL, CPMK, weekly plan, and references."""
    raw_html = fp.read_text(encoding="utf-8", errors="replace")
    no_comments = re.sub(r"<!--.*?-->", "", raw_html, flags=re.S)

    extractor = _TableExtractor()
    extractor.feed(raw_html)
    tables = extractor.tables

    t0 = {r[0]: r[1:] for r in tables[0] if len(r) >= 2}
    nama_mk = _norm_space(t0.get("Nama Mata Kuliah", [fp.stem])[0]).upper()
    kode_raw = _norm_space(t0.get("Kode Mata Kuliah / SKS", [""])[0]).split("/")[0].strip()
    kode_mk = KODE_MK_OVERRIDE.get(nama_mk, kode_raw)
    koordinator = _norm_space(t0.get("Dosen Penanggung Jawab", [""])[0])

    tahun_ajaran = ""
    for row in tables[2]:
        if len(row) >= 2 and "TAHUN AJARAN" in row[0].upper():
            tahun_ajaran = _norm_space(row[1])

    cpls: list[tuple[str, str]] = []
    cpmks: list[tuple[str, str]] = []
    for row in tables[3]:
        if len(row) >= 2:
            head = row[0].strip().upper()
            if re.match(r"^CPL[-A-Z0-9]+$", head):
                cpls.append((head, _norm_space(row[1])))
            elif re.match(r"^CPMK[-A-Z0-9]+$", head):
                cpmks.append((head, _norm_space(row[1])))

    m_desc = re.search(r"Deskripsi Singkat MK\s*</td>\s*<td[^>]*>(.*?)</td>", no_comments, re.S | re.I)
    m_pus = re.search(r"Pustaka\s*</td>\s*<td[^>]*>(.*?)</td>", no_comments, re.S | re.I)
    deskripsi_mk = _norm_space(" ".join(_clean_html_lines(m_desc.group(1)))) if m_desc else ""
    pustaka_lines = _clean_html_lines(m_pus.group(1)) if m_pus else []
    pustaka = _parse_pustaka_lines(pustaka_lines)

    pertemuan: list[dict] = []
    for row in tables[5][3:]:
        if row and row[0].isdigit() and len(row) >= 8:
            minggu = int(row[0])
            materi = _norm_space(row[2])
            pertemuan.append({
                "pertemuan_id": f"{kode_mk}_P{minggu:02d}",
                "name": f"P{minggu}: {_short_label(materi, 44)}",
                "kode_mk": kode_mk,
                "minggu_ke": minggu,
                "sub_cpmk": _norm_space(row[1]),
                "materi": materi,
                "pembelajaran": _norm_space(row[3]),
                "durasi": _norm_space(row[4]),
                "teknik_penilaian": _norm_space(row[5]),
                "indikator": _norm_space(row[6]),
                "bobot": _norm_space(row[7]),
            })

    return {
        "kode_mk": kode_mk,
        "kode_mk_rps": kode_raw,
        "nama_mk": nama_mk,
        "koordinator_rps": koordinator,
        "tahun_ajaran_rps": tahun_ajaran,
        "deskripsi_mk": deskripsi_mk,
        "cpls": cpls,
        "cpmks": cpmks,
        "pertemuan": pertemuan,
        "pustaka": pustaka,
    }


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    from fastembed import TextEmbedding

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_files = sorted(
        fp for fp in RPS_DIR.rglob("*.html")
        if not any(part.endswith("_files") for part in fp.parts)
    )
    if not html_files:
        raise SystemExit(f"Tidak ada file HTML ditemukan di {RPS_DIR}")

    mk_meta_rows: list[dict] = []
    cpl_nodes: dict[str, str] = {}
    cpl_rel_rows: list[dict] = []
    cpmk_rows: list[dict] = []
    pertemuan_rows: list[dict] = []
    pustaka_nodes: dict[str, dict] = {}
    pustaka_rel_rows: list[dict] = []
    chunk_rows: list[dict] = []
    seen_kode_mk: set[str] = set()

    for fp in html_files:
        parsed = parse_rps_file(fp)
        kode_mk = parsed["kode_mk"]
        nama_mk = parsed["nama_mk"]
        if kode_mk in seen_kode_mk:
            print(f"Melewati duplikat RPS: {fp.relative_to(RPS_DIR)} ({kode_mk} {nama_mk})")
            continue
        seen_kode_mk.add(kode_mk)

        mk_meta_rows.append({
            "kode_mk": kode_mk,
            "kode_mk_rps": parsed["kode_mk_rps"],
            "nama_mk": nama_mk,
            "koordinator_rps": parsed["koordinator_rps"],
            "tahun_ajaran_rps": parsed["tahun_ajaran_rps"],
            "deskripsi_mk": parsed["deskripsi_mk"],
        })

        for kode_cpl, desc in parsed["cpls"]:
            if kode_cpl not in cpl_nodes or len(desc) > len(cpl_nodes[kode_cpl]):
                cpl_nodes[kode_cpl] = desc
            cpl_rel_rows.append({"kode_mk": kode_mk, "kode_cpl": kode_cpl})

        for kode_cpmk, desc in parsed["cpmks"]:
            cpmk_id = f"{kode_mk}_{kode_cpmk}"
            cpmk_rows.append({
                "cpmk_id": cpmk_id,
                "kode_cpmk": kode_cpmk,
                "name": f"{kode_cpmk} ({nama_mk[:24]})",
                "kode_mk": kode_mk,
                "deskripsi": desc,
            })
            for idx, txt in enumerate(_chunk_text(f"[{nama_mk} - {kode_cpmk}]", desc), 1):
                chunk_rows.append({
                    "chunk_id": f"{kode_mk}_{kode_cpmk}_{idx}",
                    "kode_mk": kode_mk,
                    "nama_mk": nama_mk,
                    "tipe": "CPMK",
                    "minggu_ke": 0,
                    "teks": txt,
                })

        for p in parsed["pertemuan"]:
            pertemuan_rows.append(p)
            body = f"Materi: {p['materi']} | Sub-CPMK: {p['sub_cpmk']}"
            for idx, txt in enumerate(
                _chunk_text(f"[{nama_mk} - Minggu {p['minggu_ke']}]", body), 1
            ):
                chunk_rows.append({
                    "chunk_id": f"{p['pertemuan_id']}_{idx}",
                    "kode_mk": kode_mk,
                    "nama_mk": nama_mk,
                    "tipe": "Pertemuan",
                    "minggu_ke": p["minggu_ke"],
                    "teks": txt,
                })

        for jenis, ref in parsed["pustaka"]:
            pid = "PUST_" + hashlib.sha1(ref.lower().encode("utf-8")).hexdigest()[:10]
            if pid not in pustaka_nodes:
                pustaka_nodes[pid] = {
                    "pustaka_id": pid,
                    "name": _short_label(ref, 60),
                    "referensi": ref,
                }
            pustaka_rel_rows.append({
                "kode_mk": kode_mk,
                "pustaka_id": pid,
                "jenis": jenis,
            })
            for idx, txt in enumerate(
                _chunk_text(f"[{nama_mk} - Pustaka {jenis}]", ref), 1
            ):
                chunk_rows.append({
                    "chunk_id": f"{kode_mk}_{pid}_{idx}",
                    "kode_mk": kode_mk,
                    "nama_mk": nama_mk,
                    "tipe": "Pustaka",
                    "minggu_ke": 0,
                    "teks": txt,
                })

        if parsed["deskripsi_mk"]:
            for idx, txt in enumerate(
                _chunk_text(f"[{nama_mk} - Deskripsi MK]", parsed["deskripsi_mk"]), 1
            ):
                chunk_rows.append({
                    "chunk_id": f"{kode_mk}_DESC_{idx}",
                    "kode_mk": kode_mk,
                    "nama_mk": nama_mk,
                    "tipe": "Deskripsi",
                    "minggu_ke": 0,
                    "teks": txt,
                })

    print(f"Menghasilkan embedding ({EMBED_MODEL}) untuk {len(chunk_rows)} chunk RPS...")
    embedder = TextEmbedding(EMBED_MODEL)
    vectors = list(embedder.embed([row["teks"] for row in chunk_rows]))
    for row, vec in zip(chunk_rows, vectors):
        row["embedding"] = "|".join(f"{float(v):.6f}" for v in vec)

    write_csv(
        OUT_DIR / "rps_mk_meta.csv",
        ["kode_mk", "kode_mk_rps", "nama_mk", "koordinator_rps", "tahun_ajaran_rps", "deskripsi_mk"],
        mk_meta_rows,
    )
    write_csv(
        OUT_DIR / "rps_cpl.csv",
        ["kode_cpl", "name", "deskripsi"],
        [{"kode_cpl": k, "name": k, "deskripsi": v} for k, v in sorted(cpl_nodes.items())],
    )
    write_csv(OUT_DIR / "rps_mk_cpl.csv", ["kode_mk", "kode_cpl"], cpl_rel_rows)
    write_csv(
        OUT_DIR / "rps_cpmk.csv",
        ["cpmk_id", "kode_cpmk", "name", "kode_mk", "deskripsi"],
        cpmk_rows,
    )
    write_csv(
        OUT_DIR / "rps_pertemuan.csv",
        [
            "pertemuan_id", "name", "kode_mk", "minggu_ke", "sub_cpmk",
            "materi", "pembelajaran", "durasi", "teknik_penilaian", "indikator", "bobot",
        ],
        pertemuan_rows,
    )
    write_csv(
        OUT_DIR / "rps_pustaka.csv",
        ["pustaka_id", "name", "referensi"],
        list(pustaka_nodes.values()),
    )
    write_csv(
        OUT_DIR / "rps_mk_pustaka.csv",
        ["kode_mk", "pustaka_id", "jenis"],
        pustaka_rel_rows,
    )
    write_csv(
        OUT_DIR / "rps_chunks.csv",
        ["chunk_id", "kode_mk", "nama_mk", "tipe", "minggu_ke", "teks", "embedding"],
        chunk_rows,
    )

    print("Selesai! Ringkasan file CSV RPS di Data/csv/:")
    print(f"  - rps_mk_meta.csv  : {len(mk_meta_rows)} mata kuliah")
    print(f"  - rps_cpl.csv      : {len(cpl_nodes)} CPL unik ({len(cpl_rel_rows)} relasi)")
    print(f"  - rps_cpmk.csv     : {len(cpmk_rows)} CPMK")
    print(f"  - rps_pertemuan.csv: {len(pertemuan_rows)} pertemuan")
    print(f"  - rps_pustaka.csv  : {len(pustaka_nodes)} pustaka unik ({len(pustaka_rel_rows)} relasi)")
    print(f"  - rps_chunks.csv   : {len(chunk_rows)} chunks (dimensi={len(vectors[0])})")


if __name__ == "__main__":
    main()
