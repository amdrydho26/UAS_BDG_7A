import { LiquidGlass } from '../vendor/liquidglass/index.js'
import type { GlassConfig } from '../vendor/liquidglass/defaults.js'

const shared: Partial<GlassConfig> = {
  refraction: 0.72,
  chromAberration: 0.018,
  edgeHighlight: 0.08,
  specular: 0.12,
  fresnel: 0.35,
  distortion: 0,
  opacity: 0.18,
  saturation: 0.45,
  tintStrength: 0.04,
  brightness: 0.05,
  shadowOpacity: 0,
}

export const CHAT_GLASS_CONFIG = JSON.stringify({
  ...shared,
  blurAmount: 0.16,
  cornerRadius: 22,
  zRadius: 34,
  shadowSpread: 14,
  shadowOffsetY: 8,
})

export const STATUS_GLASS_CONFIG = JSON.stringify({
  ...shared,
  blurAmount: 0.16,
  cornerRadius: 16,
  zRadius: 18,
  tintStrength: 0.08,
  shadowSpread: 10,
  shadowOffsetY: 4,
})

let activeGlass: LiquidGlass | null = null
let generation = 0

export async function mountLiquidGlass(
  root: HTMLElement,
  glasses: HTMLElement[],
): Promise<LiquidGlass | null> {
  if (glasses.length === 0) return null
  const mine = ++generation

  try {
    // The shader rasterises the page's own webfaces; loading them after
    // init would leave the captured text on fallback glyphs.
    await document.fonts.ready
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => resolve())
    })

    const instance = await LiquidGlass.init({
      root,
      glassElements: glasses,
      defaults: shared,
    })

    // A cleanup (or a stricter dev remount) happened while init was
    // awaiting fonts. Tear the orphan down instead of leaking it.
    if (mine !== generation) {
      instance.destroy()
      return null
    }

    // The library locks selection to protect drag mode; these panels are
    // stationary, and chat answers must stay selectable.
    root.style.removeProperty('user-select')
    root.style.removeProperty('-webkit-user-select')

    activeGlass = instance
    return instance
  } catch (error) {
    console.warn('Efek liquid glass tidak tersedia, memakai fallback CSS.', error)
    if (mine === generation) activeGlass = null
    return null
  }
}

export function unmountLiquidGlass(): void {
  generation += 1
  activeGlass?.destroy()
  activeGlass = null
}

/**
 * The graph paints straight into a <canvas>, so pan/zoom/physics frames
 * never touch the DOM. Tell the shader when those pixels changed.
 */
export function markGraphChanged(element: HTMLElement | null): void {
  if (!activeGlass || !element) return
  activeGlass.markChanged(element)
}
