import type { SVGProps } from 'react'

type IconProps = SVGProps<SVGSVGElement>

function Stroke({ children, ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {children}
    </svg>
  )
}

export function SparkleIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" {...props}>
      <path d="M12 2.6c.5 4.8 2.1 6.9 6.9 7.4-4.8.5-6.4 2.6-6.9 7.4-.5-4.8-2.1-6.9-6.9-7.4 4.8-.5 6.4-2.6 6.9-7.4Z" />
      <path d="M19 13.6c.3 2.6 1.1 3.7 3.6 4-2.5.3-3.3 1.4-3.6 4-.3-2.6-1.1-3.7-3.6-4 2.5-.3 3.3-1.4 3.6-4Z" opacity=".75" />
    </svg>
  )
}

export function CalendarIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <rect x="3.5" y="5" width="17" height="15.5" rx="3" />
      <path d="M8 3v4M16 3v4M3.5 10h17" />
    </Stroke>
  )
}

export function RouteIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <circle cx="6" cy="18" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <path d="M8.5 18H14a4 4 0 0 0 4-4v-3" />
    </Stroke>
  )
}

export function BookIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H19v15H6.5A2.5 2.5 0 0 0 4 20.5v-15Z" />
      <path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H19" />
    </Stroke>
  )
}

export function SearchIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5" />
    </Stroke>
  )
}

export function SendIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M12 19V5" />
      <path d="m5.5 11.5 6.5-6.5 6.5 6.5" />
    </Stroke>
  )
}

export function PlusIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M12 5v14M5 12h14" />
    </Stroke>
  )
}

export function ExpandIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M9 4H4v5M15 4h5v5M15 20h5v-5M9 20H4v-5" />
    </Stroke>
  )
}

export function PauseIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M9 5v14M15 5v14" />
    </Stroke>
  )
}

export function PlayIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" {...props}>
      <path d="M8 5.6c0-.8.9-1.3 1.6-.9l9 6.4c.6.4.6 1.4 0 1.8l-9 6.4c-.7.4-1.6-.1-1.6-.9V5.6Z" />
    </svg>
  )
}

export function CloseIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="m6 6 12 12M18 6 6 18" />
    </Stroke>
  )
}

export function CopyIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <rect x="9" y="9" width="11" height="11" rx="2.5" />
      <path d="M15 9V6.5A2.5 2.5 0 0 0 12.5 4H6.5A2.5 2.5 0 0 0 4 6.5v6A2.5 2.5 0 0 0 6.5 15H9" />
    </Stroke>
  )
}

export function CheckIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="m5 12.5 4.5 4.5L19 6.5" />
    </Stroke>
  )
}

export function ChevronDownIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="m6 9 6 6 6-6" />
    </Stroke>
  )
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="m9 6 6 6-6 6" />
    </Stroke>
  )
}

export function GraphIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <circle cx="6" cy="6" r="2.4" />
      <circle cx="18" cy="8" r="2.4" />
      <circle cx="10" cy="18" r="2.4" />
      <path d="m8 7 7.6 1M7.4 8.2l1.9 7.4M16.6 10l-4.9 6.1" />
    </Stroke>
  )
}

export function DatabaseIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <ellipse cx="12" cy="5.5" rx="7.5" ry="3" />
      <path d="M4.5 5.5v13c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-13" />
      <path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3" />
    </Stroke>
  )
}

export function BoltIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M13 3 5 13.5h5.5L10 21l8-10.5h-5.5L13 3Z" />
    </Stroke>
  )
}

export function LayersIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="m12 3 8.5 4.5L12 12 3.5 7.5 12 3Z" />
      <path d="m3.5 12.5 8.5 4.5 8.5-4.5M3.5 17l8.5 4.5L20.5 17" />
    </Stroke>
  )
}

export function ChatIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M20.5 12a8.5 8.5 0 0 1-8.5 8.5c-1.4 0-2.8-.3-4-1L3.5 21l1.5-4.6a8.5 8.5 0 1 1 15.5-4.4Z" />
    </Stroke>
  )
}

export function RefreshIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <path d="M20 11a8 8 0 0 0-14.5-4.5L4 8" />
      <path d="M4 4v4h4" />
      <path d="M4 13a8 8 0 0 0 14.5 4.5L20 16" />
      <path d="M20 20v-4h-4" />
    </Stroke>
  )
}

export function ZoomInIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5M11 8.5v5M8.5 11h5" />
    </Stroke>
  )
}

export function ZoomOutIcon(props: IconProps) {
  return (
    <Stroke {...props}>
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5M8.5 11h5" />
    </Stroke>
  )
}

export function BrandSparkle(props: IconProps) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden="true" {...props}>
      <defs>
        <linearGradient id="brand-gradient" x1="4" y1="4" x2="28" y2="28" gradientUnits="userSpaceOnUse">
          <stop stopColor="#38bdf8" />
          <stop offset="1" stopColor="#2dd4bf" />
        </linearGradient>
      </defs>
      <path
        d="M16 3.5c.7 6.6 2.9 9.4 9.5 10.1-6.6.7-8.8 3.5-9.5 10.1-.7-6.6-2.9-9.4-9.5-10.1 6.6-.7 8.8-3.5 9.5-10.1Z"
        fill="url(#brand-gradient)"
      />
      <path
        d="M25 20.5c.3 3 1.4 4.2 4.4 4.5-3 .3-4.1 1.5-4.4 4.5-.3-3-1.4-4.2-4.4-4.5 3-.3 4.1-1.5 4.4-4.5Z"
        fill="url(#brand-gradient)"
        opacity=".85"
      />
    </svg>
  )
}
