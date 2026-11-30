import React, { useEffect, useMemo, useState } from 'react'
import { Search, Utensils, Apple, Dumbbell } from 'lucide-react'
import { api } from '../api/client'
import { ExercisesCatalogue } from './ExercisesCatalogue'
import { searchItems } from '../utils/search'
import { label } from '../utils/exercises'

// The Catalogue tab: exercises, foods and recipes, each searchable, so a user can look an
// item up (nutrition, allergens, time, cost) before logging it.

type Kind = 'exercises' | 'foods' | 'recipes'

export const CatalogueBrowser: React.FC = () => {
  const [kind, setKind] = useState<Kind>('exercises')
  return (
    <div>
      <div style={{ maxWidth: '1000px', margin: '0 auto', padding: '1.5rem 1rem 0' }}>
        <div className="segmented" role="group" aria-label="Catalogue" style={{ maxWidth: '480px' }}>
          {([
            ['exercises', 'Exercises', Dumbbell],
            ['foods', 'Foods', Apple],
            ['recipes', 'Recipes', Utensils],
          ] as const).map(([k, text, Icon]) => (
            <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}>
              <Icon size={16} aria-hidden="true" /> {text}
            </button>
          ))}
        </div>
      </div>
      {kind === 'exercises' ? <ExercisesCatalogue /> : <FoodRecipeSearch kind={kind} />}
    </div>
  )
}

const nutrient = (food: any, code: string): number | null => {
  const n = (food.nutrients ?? []).find((x: any) => x.nutrient_code === code)
  return n ? Number(n.amount_per_100g) : null
}

const FoodRecipeSearch: React.FC<{ kind: 'foods' | 'recipes' }> = ({ kind }) => {
  const [items, setItems] = useState<any[]>([])
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    const load = kind === 'foods' ? api.allFoods() : api.allRecipes()
    load
      .then((data) => alive && setItems(data))
      .catch(() => alive && setError(`Could not load ${kind}.`))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [kind])

  const results = useMemo(
    () =>
      kind === 'foods'
        ? searchItems(items, query, (f) => f.name, (f) => [f.food_category, f.cuisine_code, ...(f.allergens ?? [])])
        : searchItems(items, query, (r) => r.name, (r) => [r.cuisine_code, ...(r.meal_types ?? []), ...(r.diet_tags ?? [])]),
    [items, query, kind]
  )

  return (
    <div style={{ maxWidth: '1000px', margin: '0 auto', padding: '1.25rem 1rem 1.5rem' }}>
      <h1 style={{ marginBottom: '0.25rem' }}>{kind === 'foods' ? 'Foods' : 'Recipes'}</h1>
      <p style={{ marginBottom: '1rem' }}>
        {kind === 'foods'
          ? 'Nutrition per 100 g from USDA FoodData Central and the Indian Food Composition Tables, plus your own foods.'
          : 'Per-serving nutrition is calculated from the ingredients.'}
      </p>

      <div className="card" style={{ padding: '1rem', marginBottom: '1rem' }}>
        <label htmlFor={`search-${kind}`} className="sr-only">Search {kind}</label>
        <div style={{ position: 'relative' }}>
          <Search size={16} aria-hidden="true" style={{ position: 'absolute', left: '0.85rem', top: '50%', transform: 'translateY(-50%)', color: 'var(--text-dim)' }} />
          <input
            id={`search-${kind}`}
            className="form-input"
            style={{ paddingLeft: '2.4rem' }}
            placeholder={kind === 'foods' ? 'Search, e.g. paneer, dairy, fish, gluten' : 'Search, e.g. dal, breakfast, vegan, high protein, mexican'}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <p style={{ fontSize: '0.8rem', marginTop: '0.5rem' }} aria-live="polite">
          {loading ? 'Loading…' : `${results.length} of ${items.length} ${kind}`}
        </p>
      </div>

      {error && <p role="alert" style={{ color: 'var(--accent-rose)' }}>{error}</p>}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '0.875rem' }}>
        {results.map((it) =>
          kind === 'foods' ? (
            <div key={it.id} className="card" style={{ padding: '1rem 1.1rem' }}>
              <div style={{ fontWeight: 700, color: 'var(--text-main)' }}>{it.name}</div>
              <div style={{ fontSize: '0.8rem', marginBottom: '0.6rem' }}>
                {label(it.food_category)} · {it.serving_description}{it.is_custom ? ' · your food' : ''}{it.approximate ? ' · approximate' : ''}
              </div>
              <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.85rem', flexWrap: 'wrap' }}>
                <span><strong style={{ color: 'var(--text-main)' }}>{Math.round(nutrient(it, 'energy_kcal') ?? 0)}</strong> kcal</span>
                <span><strong style={{ color: 'var(--text-main)' }}>{nutrient(it, 'protein_g') ?? 0}</strong> g protein</span>
                <span>{nutrient(it, 'carbs_g') ?? 0} g carbs</span>
                <span>{nutrient(it, 'fat_g') ?? 0} g fat</span>
              </div>
              <div style={{ fontSize: '0.75rem', marginTop: '0.5rem' }}>
                per 100 g{it.allergens?.length ? ` · contains ${it.allergens.map(label).join(', ').toLowerCase()}` : ''}
              </div>
            </div>
          ) : (
            <div key={it.id} className="card" style={{ padding: '1rem 1.1rem' }}>
              <div style={{ fontWeight: 700, color: 'var(--text-main)' }}>{it.name}</div>
              <div style={{ fontSize: '0.8rem', marginBottom: '0.6rem' }}>
                {label(it.cuisine_code)} · {(it.meal_types ?? []).map(label).join(', ')} · {it.total_minutes} min
                {it.cost_minor_per_serving ? ` · ₹${Math.round(it.cost_minor_per_serving / 100)}` : ''}
              </div>
              <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.85rem', flexWrap: 'wrap' }}>
                <span><strong style={{ color: 'var(--text-main)' }}>{Math.round(Number(it.per_serving_nutrients?.calories ?? 0))}</strong> kcal</span>
                <span><strong style={{ color: 'var(--text-main)' }}>{Math.round(Number(it.per_serving_nutrients?.protein_g ?? 0))}</strong> g protein</span>
                <span>{Math.round(Number(it.per_serving_nutrients?.carbs_g ?? 0))} g carbs</span>
                <span>{Math.round(Number(it.per_serving_nutrients?.fat_g ?? 0))} g fat</span>
              </div>
              <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', marginTop: '0.6rem' }}>
                {(it.diet_tags ?? []).map((t: string) => (
                  <span key={t} className="badge badge-blue">{label(t)}</span>
                ))}
              </div>
            </div>
          )
        )}
      </div>
      {!loading && results.length === 0 && (
        <div className="empty-state" style={{ marginTop: '1rem' }}>
          <h3>No {kind} match “{query}”</h3>
          <p>Try fewer words, or a category such as {kind === 'foods' ? '“legumes” or “dairy”' : '“breakfast” or “vegan”'}.</p>
        </div>
      )}
    </div>
  )
}
