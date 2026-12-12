# Backend GraphRAG — UAS Basis Data Graf

Backend Flask untuk Text2Cypher + Hybrid GraphRAG (Neo4j + Groq + Vector Index).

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

Isi `App/.env` (lihat contoh nilai yang sudah ada):

- `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`
- `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_REASONING_EFFORT`
- `APP_PORT` (default `5067`)

Endpoint API: `/api/health`, `/api/status`, `/api/schema`, `/api/neo4j-config`, `/api/ask`, `/api/ask_stream`.

Backend menyajikan build React dari `frontend/dist`. Jalankan `npm run build` di folder `frontend` bila ingin build manual.
