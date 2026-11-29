export type ThemeId = 'ink' | 'grape' | 'teal' | 'berry'

export interface ThemeDefinition {
  id: ThemeId
  name: string
  label: string
  color: string
  gradient: string
}

export const AVAILABLE_THEMES: ThemeDefinition[] = [
  { id: 'ink', name: 'Ink', label: 'Sunset Ink', color: '#2A1410', gradient: '#2A1410' },
  { id: 'grape', name: 'Grape', label: 'Grape', color: '#5B21B6', gradient: '#5B21B6' },
  { id: 'teal', name: 'Teal', label: 'Deep Teal', color: '#0D5C63', gradient: '#0D5C63' },
  { id: 'berry', name: 'Berry', label: 'Berry', color: '#9F1239', gradient: '#9F1239' },
]

const STORAGE_KEY = 'titan_theme_id'

export function getStoredTheme(): ThemeId {
  try {
    const val = localStorage.getItem(STORAGE_KEY)
    if (val && AVAILABLE_THEMES.some((t) => t.id === val)) {
      return val as ThemeId
    }
  } catch (e) {
    console.warn('Could not read theme from storage', e)
  }
  return 'ink'
}

export function applyTheme(themeId: ThemeId): void {
  try {
    localStorage.setItem(STORAGE_KEY, themeId)
  } catch (e) {
    console.warn('Could not save theme to storage', e)
  }

  // Apply to document element
  document.documentElement.setAttribute('data-theme', themeId)
}

export function initTheme(): ThemeId {
  const current = getStoredTheme()
  applyTheme(current)
  return current
}
