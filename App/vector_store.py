"""Neo4j Native Vector Index retrieval for RPS semantic search (Hybrid GraphRAG)."""
from __future__ import annotations

import os
from functools import lru_cache

from core import PublicError, read_db

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

INDEX_NAME = "rps_chunk_embedding"
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


@lru_cache(maxsize=1)
def get_embedder():
    from fastembed import TextEmbedding
    return TextEmbedding(EMBED_MODEL)


def cache_status() -> dict:
    """Inspect live Neo4j native vector index state and indexed chunk count."""
    try:
        idxs = read_db(
            "SHOW VECTOR INDEXES YIELD name, state, populationPercent "
            "WHERE name = $name RETURN name, state, populationPercent",
            {"name": INDEX_NAME},
            max_rows=5,
        )
        chunks = read_db(
            "MATCH (c:ChunkRPS) RETURN count(c) AS total",
            max_rows=1,
        )
        total_chunks = int(chunks[0]["total"]) if chunks else 0
        if not idxs:
            return {
                "backend": "neo4j-native-vector",
                "index": INDEX_NAME,
                "state": "NOT_CREATED",
                "chunks": total_chunks,
                "model": EMBED_MODEL,
            }
        info = idxs[0]
        return {
            "backend": "neo4j-native-vector",
            "index": info.get("name", INDEX_NAME),
            "state": info.get("state", "UNKNOWN"),
            "population_percent": info.get("populationPercent"),
            "chunks": total_chunks,
            "model": EMBED_MODEL,
        }
    except Exception as exc:
        return {
            "backend": "neo4j-native-vector",
            "index": INDEX_NAME,
            "state": "ERROR",
            "error": str(exc)[:200],
            "model": EMBED_MODEL,
        }


def search_vectors(question: str, top_k: int = 6) -> list[dict]:
    """Embed user question and run Neo4j vector search + 1-hop graph expansion."""
    status = cache_status()
    if status.get("state") != "ONLINE":
        raise PublicError('Indeks pencarian semantik RPS belum siap.', 503)
    if status.get("chunks", 0) == 0:
        return []

    query_vec = [float(x) for x in next(get_embedder().embed([question]))]
    cypher = (
        "CALL db.index.vector.queryNodes($index_name, $top_k, $embedding) "
        "YIELD node, score "
        "MATCH (node)-[:BAGIAN_DARI_RPS]->(m:Matakuliah) "
        "OPTIONAL MATCH (m)-[:MEMBUTUHKAN_PRASYARAT]->(syarat:Matakuliah) "
        "OPTIONAL MATCH (m)-[:MENDUKUNG_CPL]->(cpl:CPL) "
        "RETURN m.kode_mk AS kode_mk, "
        "       m.nama_mk AS nama_mk, "
        "       m.jenis_mk AS jenis_mk, "
        "       m.semester AS semester, "
        "       node.tipe AS bagian, "
        "       node.minggu_ke AS minggu_ke, "
        "       node.teks AS teks, "
        "       score AS score, "
        "       collect(DISTINCT syarat.nama_mk) AS prasyarat, "
        "       collect(DISTINCT cpl.kode_cpl) AS cpl "
        "ORDER BY score DESC"
    )
    rows = read_db(
        cypher,
        {"index_name": INDEX_NAME, "top_k": top_k, "embedding": query_vec},
        max_rows=top_k,
    )
    for row in rows:
        if row.get("score") is not None:
            row["score"] = round(float(row["score"]), 4)
    return rows


def build_index() -> dict:
    """Report index build instructions/status (vectors are loaded via scripts/import_rps.cypher)."""
    return cache_status()
