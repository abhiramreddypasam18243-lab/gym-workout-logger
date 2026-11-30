// Shared fuzzy-ish search for pickers: every word of the query must appear in one of the
// item's fields (any order, case-insensitive); results are ranked so names that start with
// the query come first, then names with a word starting with it, then any other match.

export function normalize(text: string | null | undefined): string {
  return (text ?? '')
    .toLowerCase()
    .replace(/[_-]/g, ' ')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
}

export function searchItems<T>(
  items: T[],
  query: string,
  name: (item: T) => string,
  extra: (item: T) => Array<string | null | undefined> = () => []
): T[] {
  const q = normalize(query).trim()
  if (!q) return items
  const words = q.split(/\s+/)
  const scored: Array<{ item: T; score: number; index: number }> = []
  items.forEach((item, index) => {
    const n = normalize(name(item))
    const haystack = [n, ...extra(item).map(normalize)].join(' | ')
    if (!words.every((w) => haystack.includes(w))) return
    let score = 3
    if (n.startsWith(q)) score = 0
    else if (n.split(/[\s(),/&]+/).some((part) => part.startsWith(words[0]))) score = 1
    else if (n.includes(q)) score = 2
    scored.push({ item, score, index })
  })
  scored.sort((a, b) => a.score - b.score || a.index - b.index)
  return scored.map((s) => s.item)
}
