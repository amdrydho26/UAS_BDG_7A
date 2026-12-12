# 🤖 Roadmap: Chatbot Jadwal Kuliah dengan Neo4j + LLM

> Proyek: Universitas Islam Riau — Teknik Informatika, Semester 2026/2027

---

## Gambaran Arsitektur

```mermaid
flowchart LR
    A["📄 Jadwal Kuliah .md"] --> B["🧹 Data Cleaning\n& Parsing"]
    B --> C["📊 Structured Data\n(JSON/CSV)"]
    C --> D["🕸️ Neo4j\nGraph Database"]
    D --> E["🔍 Cypher Query\nLayer"]
    E --> F["🤖 LLM\n(Gemini/GPT/etc)"]
    F --> G["💬 Chatbot Interface"]
    G --> H["👤 User"]
    H --> G
```

---

## Fase 1 — Analisis & Pemodelan Data

### 1.1 Identifikasi Entitas (Node) dalam Graf

Dari data jadwal, entitas yang dapat diekstrak:

| Node Label | Contoh Properties |
|---|---|
| `Matakuliah` | kode, nama, sks, jenis (teori/praktikum) |
| `Dosen` | nama |
| `Kelas` | nama (1A, 3B, 5G, dll.) |
| `Ruangan` | nama, gedung |
| `Jadwal` | hari, jam_mulai, jam_selesai |
| `Laboratorium` | nama, gedung |

### 1.2 Identifikasi Relasi (Edge) antar Node

```mermaid
graph LR
    D[Dosen] -- MENGAJAR --> M[Matakuliah]
    M -- DIJADWALKAN_DI --> J[Jadwal]
    J -- BERLANGSUNG_DI --> R[Ruangan/Lab]
    K[Kelas] -- MENGAMBIL --> M
    K -- HADIR_DI --> J
    M -- MEMILIKI_TIPE --> T["Teori/Praktikum"]
```

### 1.3 Contoh Skema Node Cypher

```cypher
(:Matakuliah {kode: "STI2547145", nama: "BASIS DATA GRAF", sks: 2})
(:Dosen {nama: "Prof. Dr ARBI HAZA NASUTION"})
(:Kelas {nama: "7B"})
(:Ruangan {kode: "3C.2.05", gedung: "TEKNIK C"})
(:Jadwal {hari: "Senin", jam_mulai: "08:45", jam_selesai: "10:25", tipe: "Teori"})
```

---

## Fase 2 — Data Cleaning & Parsing

> [!WARNING]
> Data dari file `.md` memiliki kualitas rendah — banyak karakter rusak (`\u003cbr\u003e`, encode error, format tidak konsisten). Ini adalah tahap **paling krusial**.

### 2.1 Tools yang Digunakan

- **Python** sebagai bahasa utama
- Library: `re`, `pandas`, `BeautifulSoup` (decode HTML entities)

### 2.2 Langkah Cleaning

1. **Decode HTML entities** — ubah `<br>` → newline, `&amp;` → `&`, dll.
2. **Normalisasi teks** — perbaiki karakter OCR rusak (e.g., `Sl` → `Selasa`, `Ki` → `Kamis`)
3. **Ekstrak field** per baris tabel:
   - Hari, Jam Mulai–Selesai
   - Jenis Pertemuan (Teori/Praktikum) + SKS
   - Kode & Nama Matakuliah
   - Kelas, Ruangan, Dosen
4. **Validasi data** — pastikan kode matakuliah konsisten, format jam valid
5. **Export ke JSON/CSV** sebagai intermediate format

### 2.3 Contoh Output JSON Terstruktur

```json
{
  "hari": "Senin",
  "jam_mulai": "08:45",
  "jam_selesai": "10:25",
  "tipe": "Teori",
  "sks": 2,
  "matakuliah_kode": "STI2547145",
  "matakuliah_nama": "BASIS DATA GRAF",
  "kelas": "7B",
  "ruangan": "3C.2.05",
  "gedung": "TEKNIK C",
  "dosen": "Prof. Dr ARBI HAZA NASUTION"
}
```

---

## Fase 3 — Setup Neo4j & Import Data

### 3.1 Setup Neo4j

```bash
# Opsi 1: Neo4j Desktop (lokal, recommended untuk dev)
# Download: https://neo4j.com/download/

# Opsi 2: Docker
docker run -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/password \
  neo4j:latest

# Opsi 3: Neo4j AuraDB (cloud gratis)
# https://neo4j.com/cloud/aura-free/
```

### 3.2 Script Import (Python + neo4j driver)

```python
from neo4j import GraphDatabase

driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))

def import_jadwal(tx, entry):
    tx.run("""
        MERGE (mk:Matakuliah {kode: $kode})
          ON CREATE SET mk.nama = $nama, mk.sks = $sks

        MERGE (d:Dosen {nama: $dosen})

        MERGE (k:Kelas {nama: $kelas})

        MERGE (r:Ruangan {kode: $ruangan, gedung: $gedung})

        CREATE (j:Jadwal {
            hari: $hari,
            jam_mulai: $jam_mulai,
            jam_selesai: $jam_selesai,
            tipe: $tipe
        })

        MERGE (d)-[:MENGAJAR]->(mk)
        MERGE (k)-[:MENGAMBIL]->(mk)
        CREATE (j)-[:BERLANGSUNG_DI]->(r)
        CREATE (j)-[:MEMUAT]->(mk)
        CREATE (k)-[:HADIR_DI]->(j)
    """, **entry)
```

### 3.3 Contoh Query Cypher untuk Verifikasi

```cypher
// Semua jadwal Senin
MATCH (j:Jadwal {hari: "Senin"})-[:MEMUAT]->(mk:Matakuliah)
RETURN j.jam_mulai, j.tipe, mk.nama ORDER BY j.jam_mulai

// Jadwal dosen tertentu
MATCH (d:Dosen {nama: "Prof. Dr ARBI HAZA NASUTION"})-[:MENGAJAR]->(mk)
MATCH (j:Jadwal)-[:MEMUAT]->(mk)
RETURN mk.nama, j.hari, j.jam_mulai, j.jam_selesai

// Matakuliah kelas 7B
MATCH (k:Kelas {nama: "7B"})-[:HADIR_DI]->(j:Jadwal)-[:MEMUAT]->(mk)
RETURN mk.nama, j.hari, j.jam_mulai
```

---

## Fase 4 — Query Layer (LLM ↔ Neo4j)

### 4.1 Dua Pendekatan Integrasi

#### Pendekatan A: Text-to-Cypher (Recommended)
LLM mengubah pertanyaan natural language → query Cypher → eksekusi di Neo4j.

```mermaid
sequenceDiagram
    User->>Chatbot: "Siapa dosen BASIS DATA GRAF?"
    Chatbot->>LLM: Translate to Cypher
    LLM-->>Chatbot: MATCH (d)-[:MENGAJAR]->(:Matakuliah {nama:"BASIS DATA GRAF"}) RETURN d.nama
    Chatbot->>Neo4j: Execute Cypher
    Neo4j-->>Chatbot: ["Prof. Dr ARBI HAZA NASUTION", "AUSE LABELLAPANSA", ...]
    Chatbot->>LLM: Format result as natural answer
    LLM-->>User: "Dosen yang mengajar BASIS DATA GRAF adalah..."
```

#### Pendekatan B: GraphRAG
Gunakan Neo4j sebagai knowledge base untuk Retrieval Augmented Generation (RAG).

### 4.2 Stack Teknologi yang Direkomendasikan

| Komponen | Pilihan |
|---|---|
| LLM | Gemini 1.5 Pro / GPT-4o / LLaMA 3 (lokal) |
| Orchestration | LangChain atau LlamaIndex |
| Neo4j Integration | `langchain-neo4j` atau `neo4j` Python driver |
| Chatbot Interface | Streamlit / Gradio / FastAPI |
| Embedding (opsional) | `text-embedding-004` (Google) |

### 4.3 Contoh dengan LangChain

```python
from langchain_neo4j import GraphCypherQAChain, Neo4jGraph
from langchain_google_genai import ChatGoogleGenerativeAI

graph = Neo4jGraph(url="bolt://localhost:7687", username="neo4j", password="password")

llm = ChatGoogleGenerativeAI(model="gemini-1.5-pro")

chain = GraphCypherQAChain.from_llm(
    llm=llm,
    graph=graph,
    verbose=True,
    allow_dangerous_requests=True
)

response = chain.invoke("Kapan jadwal kuliah Basis Data Graf untuk kelas 7B?")
```

---

## Fase 5 — Chatbot Interface

### 5.1 Contoh dengan Streamlit

```python
import streamlit as st

st.title("🎓 Chatbot Jadwal Kuliah UIR - Teknik Informatika")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

if prompt := st.chat_input("Tanyakan jadwal kuliah..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    response = chain.invoke(prompt)
    st.session_state.messages.append({"role": "assistant", "content": response["result"]})
    st.rerun()
```

### 5.2 Contoh Pertanyaan yang Bisa Dijawab Chatbot

- *"Kapan kelas 5G ada kuliah Pembelajaran Mesin?"*
- *"Ruangan mana yang dipakai untuk praktikum Basis Data Graf?"*
- *"Dosen siapa yang mengajar Algoritma dan Pemrograman II?"*
- *"Jadwal kuliah hari Jumat untuk kelas 7A apa saja?"*
- *"Apakah ada jadwal bentrok antara kelas 7B dan 7C pada hari Selasa?"*

---

## Ringkasan Urutan Pengerjaan

```mermaid
flowchart TD
    F1["📋 Fase 1\nModelkan Skema Graf\n(Node & Relasi)"]
    F2["🧹 Fase 2\nParsing & Cleaning Data\n(Python Script)"]
    F3["🗄️ Fase 3\nSetup Neo4j &\nImport Data"]
    F4["🔗 Fase 4\nIntegrasi LLM\n(LangChain + Cypher)"]
    F5["💻 Fase 5\nBangun UI Chatbot\n(Streamlit/Gradio)"]
    F6["🧪 Fase 6\nTesting & Evaluasi"]

    F1 --> F2 --> F3 --> F4 --> F5 --> F6
```

---

## Stack Teknologi Lengkap

| Layer | Teknologi |
|---|---|
| **Data Source** | Markdown file (jadwal kuliah) |
| **Data Processing** | Python, pandas, BeautifulSoup |
| **Graph Database** | Neo4j (Desktop / AuraDB) |
| **LLM** | Gemini 1.5 Pro / GPT-4o |
| **Orchestration** | LangChain / LlamaIndex |
| **Backend API** | FastAPI (opsional) |
| **Frontend** | Streamlit atau Gradio |

> [!TIP]
> Mulai dari **Fase 2 (Data Cleaning)** karena ini bottleneck utama. Data `.md` yang ada banyak karakter rusak akibat OCR atau copy-paste dari PDF. Kualitas data menentukan kualitas chatbot.

> [!NOTE]
> Untuk UAS, Fase 1–4 sudah cukup untuk proof-of-concept. Fase 5 (UI polished) bisa dikembangkan selanjutnya.
