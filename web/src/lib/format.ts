import type {Geo, Period, Session} from '../api/types'
import {PERIODS} from '../api/types'

export const num = (n: number) => n.toLocaleString()

export const clock = (t: number) =>
    new Date(t * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', second: '2-digit'})

export const dateTime = (t: number) =>
    new Date(t * 1000).toLocaleString([], {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'})

export const duration = (s: Session) =>
    s.ended ? `${Math.round(s.ended - s.started)}s` : s.active ? 'Active' : 'Unknown'

export const flag = (code?: string) =>
    code?.length === 2 ? String.fromCodePoint(...[...code.toUpperCase()].map((c) => 127397 + c.charCodeAt(0))) : ''

export const place = (g: Geo | null) => (g ? [g.city, g.country].filter(Boolean).join(', ') : 'Unknown')

export const periodName: Record<Period, string> = {'24h': '24 hours', '30d': '30 days', '1y': 'year'}

export const bucketLabel = (period: Period, t: number) => {
    const date = new Date(t * 1000)
    if (period === '24h') return date.toLocaleTimeString([], {hour: 'numeric'})
    if (period === '30d') return date.toLocaleDateString([], {month: 'short', day: 'numeric'})
    return date.toLocaleDateString([], {month: 'short', year: '2-digit'})
}

export const validatePeriod = (search: Record<string, unknown>): { period?: Period } => ({
    period: PERIODS.find((p) => p === search.period),
})
