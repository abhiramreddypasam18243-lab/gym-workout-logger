// Canonical muscle groups and equipment; must match backend/app/domain/exercises.py (D-39).
// A backend test compares these lists so the two cannot drift apart.

export const MUSCLE_GROUPS = [
  'chest',
  'back',
  'shoulders',
  'biceps',
  'triceps',
  'forearms',
  'core',
  'quads',
  'hamstrings',
  'glutes',
  'calves',
] as const

export const EQUIPMENT = [
  'barbell',
  'dumbbell',
  'kettlebell',
  'cable',
  'machine',
  'smith_machine',
  'band',
  'bodyweight',
] as const

const LABELS: Record<string, string> = {
  quads: 'Quads',
  smith_machine: 'Smith machine',
  band: 'Resistance band',
}

/** Display label for a muscle, equipment or other snake_case code ("east_asian" -> "East Asian"). */
export function label(code: string | null | undefined): string {
  if (!code) return ''
  if (LABELS[code]) return LABELS[code]
  return code
    .split('_')
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w))
    .join(' ')
}
