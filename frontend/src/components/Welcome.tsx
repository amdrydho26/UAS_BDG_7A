import {
  BookIcon,
  CalendarIcon,
  ChevronRightIcon,
  DatabaseIcon,
  LayersIcon,
  RouteIcon,
  SearchIcon,
  SparkleIcon,
  BoltIcon,
} from './icons'

const SUGGESTIONS = [
  {
    icon: CalendarIcon,
    tone: 'blue',
    title: 'Jadwal kuliah kelas 7B hari Senin',
    sub: 'Periksa jam, ruangan, dan dosen pengampu',
  },
  {
    icon: RouteIcon,
    tone: 'violet',
    title: 'Prasyarat berjenjang Basis Data Graf',
    sub: 'Telusuri rantai prasyarat dari semester awal',
  },
  {
    icon: BookIcon,
    tone: 'green',
    title: 'Materi minggu ke-6 Basis Data Graf',
    sub: 'Cek topik bahan kajian dan metode pada RPS',
  },
  {
    icon: SearchIcon,
    tone: 'amber',
    title: 'Neural network untuk deteksi objek',
    sub: 'Pencarian semantik Vector Index pada RPS',
  },
]

interface WelcomeProps {
  onSelect: (question: string) => void
}

export default function Welcome({ onSelect }: WelcomeProps) {
  return (
    <div className="welcome">
      <div className="welcome-mark">
        <SparkleIcon />
      </div>

      <div className="welcome-copy">
        <h1>Halo, mau telusuri apa?</h1>
        <p>
          Tanyakan jadwal, prasyarat, ruangan, materi RPS, atau capaian pembelajaran. Jawaban
          disusun dari graf Neo4j dan pencarian semantik.
        </p>
      </div>

      <div className="suggestions">
        {SUGGESTIONS.map((item) => {
          const Icon = item.icon
          return (
            <button
              type="button"
              className="suggestion"
              key={item.title}
              onClick={() => onSelect(item.title)}
            >
              <span className={`suggestion-icon tone-${item.tone}`}>
                <Icon />
              </span>
              <span className="suggestion-copy">
                <strong>{item.title}</strong>
                <small>{item.sub}</small>
              </span>
              <ChevronRightIcon className="suggestion-arrow" />
            </button>
          )
        })}
      </div>

      <div className="welcome-stack">
        <span>
          <DatabaseIcon /> Neo4j
        </span>
        <span className="dot-sep" />
        <span>
          <BoltIcon /> Groq
        </span>
        <span className="dot-sep" />
        <span>
          <LayersIcon /> Vector Index
        </span>
      </div>
    </div>
  )
}
