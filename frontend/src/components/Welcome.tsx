import {
  BookIcon,
  CalendarIcon,
  ChevronRightIcon,
  RouteIcon,
  SearchIcon,
} from './icons'

const SUGGESTIONS = [
  {
    icon: CalendarIcon,
    title: 'Jadwal kuliah kelas 7B hari Senin',
    sub: 'Periksa jam, ruangan, dan dosen pengampu',
  },
  {
    icon: RouteIcon,
    title: 'Prasyarat berjenjang Basis Data Graf',
    sub: 'Telusuri rantai prasyarat dari semester awal',
  },
  {
    icon: BookIcon,
    title: 'Materi minggu ke-6 Basis Data Graf',
    sub: 'Cek topik bahan kajian dan metode pada RPS',
  },
  {
    icon: SearchIcon,
    title: 'Neural network untuk deteksi objek',
    sub: 'Cari materi terkait dalam RPS',
  },
]

interface WelcomeProps {
  onSelect: (question: string) => void
}

export default function Welcome({ onSelect }: WelcomeProps) {
  return (
    <div className="welcome">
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
              <span className="suggestion-icon">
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
    </div>
  )
}
