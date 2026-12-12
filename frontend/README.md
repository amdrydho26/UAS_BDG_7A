# Frontend React — UAS Basis Data Graf

Frontend React + TypeScript + Vite untuk UI GraphRAG akademik UIR.

## Menjalankan

Cara termudah dari root proyek:

```bat
run.bat
```

`run.bat` akan build frontend, menjalankan backend Flask, membuka browser, dan menampilkan monitoring.

Mode pengembangan dengan HMR:

```bat
run-dev.bat
```

UI dev tersedia di `http://127.0.0.1:5173` dan `/api` diproxy ke backend `http://127.0.0.1:5067`.

## Perintah manual

```bat
npm install
npm run build
npm run dev
```

Build produksi disajikan langsung oleh Flask dari folder `frontend/dist`.
