export {}

declare global {
  interface Window {
    NeoVis?: {
      default?: new (config: unknown) => unknown
    }
  }
}
