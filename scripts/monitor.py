#!/usr/bin/env python3
"""Live monitoring dashboard for the UAS BDG GraphRAG system."""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

RESET = '\033[0m'
BOLD = '\033[1m'
DIM = '\033[2m'
RED = '\033[31m'
GREEN = '\033[32m'
YELLOW = '\033[33m'
CYAN = '\033[36m'

ANSI = sys.stdout.isatty()
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def paint(text: object, code: str) -> str:
    return f'{code}{text}{RESET}' if ANSI else str(text)


def enable_windows_ansi() -> None:
    if os.name == 'nt':
        os.system('')


def fetch_json(url: str, timeout: float) -> dict:
    request = urllib.request.Request(url, headers={'Accept': 'application/json'})
    with OPENER.open(request, timeout=timeout) as response:
        return json.loads(response.read().decode('utf-8'))


def fetch_ok(url: str, timeout: float = 3.0) -> bool:
    try:
        with OPENER.open(url, timeout=timeout) as response:
            return 200 <= response.status < 400
    except (urllib.error.URLError, OSError):
        return False


def port_open(host: str, port: int, timeout: float = 0.7) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def tail(path: Path, lines: int) -> list[str]:
    try:
        with path.open('rb') as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            data = b''
            while size > 0 and data.count(b'\n') <= lines:
                step = min(4096, size)
                size -= step
                handle.seek(size)
                data = handle.read(step) + data
        rows = [row for row in data.decode('utf-8', errors='replace').splitlines() if row.strip()]
        return rows[-lines:]
    except OSError:
        return []


def clear_screen() -> None:
    if ANSI:
        os.system('cls' if os.name == 'nt' else 'clear')


def fmt_duration(seconds: int) -> str:
    return str(timedelta(seconds=max(0, seconds)))


def main() -> int:
    parser = argparse.ArgumentParser(description='Dashboard monitoring GraphRAG UAS BDG.')
    parser.add_argument('--url', default='http://127.0.0.1:5067', help='URL backend Flask')
    parser.add_argument('--interval', type=float, default=5.0, help='Interval refresh detik')
    parser.add_argument('--status-interval', type=float, default=15.0, help='Interval refresh /api/status')
    parser.add_argument('--frontend-url', default='', help='URL frontend dev (opsional)')
    parser.add_argument('--neo4j-port', type=int, default=7687, help='Port Bolt Neo4j')
    parser.add_argument('--log', default='', help='File log snapshot monitoring (opsional)')
    args = parser.parse_args()

    enable_windows_ansi()

    root = Path(__file__).resolve().parent.parent
    log_dir = root / 'logs'
    backend_log = log_dir / 'backend.log'
    backend_error_log = log_dir / 'backend-error.log'

    base = args.url.rstrip('/')
    checks = 0
    failures = 0
    started = time.monotonic()
    last_status_at = 0.0
    health: dict | None = None
    status: dict | None = None
    last_error = '-'

    print('Memulai monitoring GraphRAG...')
    time.sleep(0.4)

    try:
        while True:
            checks += 1
            now = time.monotonic()

            health = None
            try:
                health = fetch_json(f'{base}/api/health', timeout=3)
            except Exception as exc:  # noqa: BLE001 - dashboard must keep running
                failures += 1
                last_error = f'{type(exc).__name__}: {exc}'

            if health is not None and (status is None or now - last_status_at >= args.status_interval):
                try:
                    status = fetch_json(f'{base}/api/status', timeout=30)
                    last_status_at = now
                except Exception as exc:  # noqa: BLE001
                    last_error = f'status: {type(exc).__name__}: {exc}'

            frontend_ok = fetch_ok(args.frontend_url) if args.frontend_url else None
            neo4j_port_ok = port_open('127.0.0.1', args.neo4j_port)

            if args.log:
                try:
                    with open(args.log, 'a', encoding='utf-8') as handle:
                        handle.write(
                            f'{datetime.now().isoformat(timespec="seconds")} '
                            f'checks={checks} backend={"up" if health else "down"} '
                            f'neo4j={"up" if neo4j_port_ok else "down"} '
                            f'groq={"ready" if status and status.get("groq_ready") else "not-ready"}\n'
                        )
                except OSError:
                    pass

            clear_screen()
            uptime = fmt_duration(int(time.monotonic() - started))
            width = 84

            print(paint(' ' * width, CYAN))
            print(paint('  GRAPH RAG | UAS BASIS DATA GRAF'.ljust(width), BOLD + CYAN))
            print(paint(f'  {base}   |   refresh {args.interval:g}s   |   Ctrl+C untuk berhenti', DIM))
            print(paint(
                f'  uptime {uptime}   |   checks {checks}   |   failures {failures}',
                DIM,
            ))
            print(paint('-' * width, CYAN))

            backend_state = paint('UP', GREEN) if health else paint('DOWN', RED)
            backend_info = ''
            if health:
                backend_info = paint(
                    f"{health.get('application', 'GraphRAG')}  "
                    f"v{health.get('version', '-')}  |  mode {health.get('mode', '-')}  "
                    f"|  port {health.get('port', '-')}",
                    DIM,
                )
            print(f'  {"BACKEND":<12} {backend_state:<18} {backend_info}')

            if args.frontend_url:
                frontend_state = paint('UP', GREEN) if frontend_ok else paint('DOWN', RED)
                print(f'  {"FRONTEND":<12} {frontend_state:<18} {paint(args.frontend_url, DIM)}')

            neo4j_ready = bool(status and status.get('neo4j_ready'))
            neo4j_state = paint('CONNECTED', GREEN) if neo4j_ready else paint('DISCONNECTED', RED)
            neo4j_info = paint(
                f"port {args.neo4j_port} {'OPEN' if neo4j_port_ok else 'CLOSED'}",
                DIM,
            )
            if neo4j_ready and status:
                neo4j_info = paint(
                    f"port {args.neo4j_port} {'OPEN' if neo4j_port_ok else 'CLOSED'}  |  "
                    f"{status.get('node_labels', 0)} label  |  "
                    f"{status.get('relationship_types', 0)} relasi",
                    DIM,
                )
            print(f'  {"NEO4J":<12} {neo4j_state:<18} {neo4j_info}')

            groq_ready = bool(status and status.get('groq_ready'))
            groq_state = paint('READY', GREEN) if groq_ready else paint('NOT READY', YELLOW)
            groq_info = paint(f"model {status.get('model', '-')}", DIM) if status else ''
            print(f'  {"GROQ":<12} {groq_state:<18} {groq_info}')

            vector = (status or {}).get('vector') or {}
            if vector:
                vector_state = paint(str(vector.get('state', 'UNKNOWN')), GREEN if vector.get('state') == 'ONLINE' else YELLOW)
                vector_info = paint(
                    f"{vector.get('chunks', 0)} chunk  |  index {vector.get('index', '-')}",
                    DIM,
                )
                print(f'  {"VECTOR":<12} {vector_state:<18} {vector_info}')
            elif status is not None:
                print(f'  {"VECTOR":<12} {paint("N/A", DIM):<18}')

            database = (status or {}).get('db', '-')
            print(f'  {"DATABASE":<12} {paint(database, DIM)}')

            print(paint('-' * width, CYAN))

            counts = (status or {}).get('label_counts') or {}
            if counts:
                order = ['Matakuliah', 'Dosen', 'Kelas', 'Ruangan', 'Jadwal', 'CPL', 'CPMK', 'Pertemuan', 'Pustaka']
                parts = [f'{label} {counts.get(label, 0)}' for label in order]
                print(paint('  SIMPUL     ' + '  |  '.join(parts), DIM))
            else:
                print(paint('  SIMPUL     menunggu data /api/status...', DIM))

            if status and status.get('neo4j_error'):
                print(paint(f"  NEO4J ERR  {status['neo4j_error']}", RED))
            if status and status.get('groq_error'):
                print(paint(f"  GROQ ERR   {status['groq_error']}", YELLOW))
            if args.frontend_url and status is None and health:
                print(paint('  INFO       status detail belum tersedia; cek log backend.', DIM))

            print(paint('-' * width, CYAN))

            backend_lines = tail(backend_log, 4)
            error_lines = tail(backend_error_log, 4)
            print(paint(f'  LOG        {backend_log}', DIM))
            if backend_lines:
                for line in backend_lines:
                    print(paint('             ' + line[:120], DIM))
            else:
                print(paint('             (belum ada output)', DIM))

            if error_lines:
                print(paint(f'  ERROR LOG  {backend_error_log}', DIM))
                for line in error_lines:
                    print(paint('             ' + line[:120], RED if 'ERROR' in line or 'Traceback' in line else DIM))

            print(paint('=' * width, CYAN))
            print(paint(f'  LAST ERROR  {last_error}', RED if last_error != '-' else DIM))
            sys.stdout.flush()

            time.sleep(max(0.5, args.interval))
    except KeyboardInterrupt:
        print('\nMonitoring dihentikan.')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
