import {keepPreviousData, queryOptions} from '@tanstack/react-query'

import {api} from './client'
import type {
    ApiToken,
    BuiltinCommands,
    CommandList,
    CredentialList,
    Period,
    ServerInfo,
    SessionCountry,
    SessionDetail,
    SessionList,
    Settings,
    Stats,
    StatsDetail,
    World,
} from './types'

export const PAGE_SIZE = 25

export const statsQuery = (period: Period) =>
    queryOptions({
        queryKey: ['stats', period],
        queryFn: () => api<Stats>(`/api/stats?period=${period}`),
        placeholderData: keepPreviousData,
    })

export const statsDetailQuery = (period: Period) =>
    queryOptions({
        queryKey: ['stats', 'detail', period],
        queryFn: () => api<StatsDetail>(`/api/stats/detail?period=${period}&tz=${new Date().getTimezoneOffset()}`),
        placeholderData: keepPreviousData,
    })

export interface SessionFilters {
    page?: number
    size?: number
    ip?: string
    text?: string
    country?: string
    since?: string
    activity?: string
    /** "min-max" seconds, either side may be empty */
    dur?: string
    sort?: string
    active?: boolean
    hassh?: string
    client?: string
    pubkey?: string
}

export const sessionsQuery = (filters: SessionFilters) =>
    queryOptions({
        queryKey: ['sessions', filters],
        queryFn: () => {
            const {page = 1, size = PAGE_SIZE, dur, active, ...rest} = filters
            const params = new URLSearchParams({limit: String(size), offset: String((page - 1) * size)})
            for (const [key, value] of Object.entries(rest)) if (value) params.set(key, String(value))
            if (dur) {
                const [min, max] = dur.split('-')
                if (min) params.set('min_seconds', min)
                if (max) params.set('max_seconds', max)
            }
            if (active) params.set('active', '1')
            return api<SessionList>(`/api/sessions?${params}`)
        },
        placeholderData: keepPreviousData,
    })

export const sessionCountriesQuery = queryOptions({
    queryKey: ['sessions', 'countries'],
    queryFn: () => api<SessionList & { countries: SessionCountry[] }>('/api/sessions?limit=1&facets=1').then((d) => d.countries),
})

export interface RankingFilters {
    page?: number
    size?: number
    q?: string
    period?: Period | 'all'
    sort?: string
}

export const RANKING_PAGE_SIZE = 20

const rankingQuery = <T>(name: 'credentials' | 'commands',
                         {page = 1, q = '', period = 'all', sort = 'count', size = RANKING_PAGE_SIZE}: RankingFilters) =>
    queryOptions({
        queryKey: [name, {page, size, q, period, sort}],
        queryFn: () => {
            const params = new URLSearchParams({
                limit: String(size),
                offset: String((page - 1) * size),
                period,
                sort,
            })
            if (q) params.set('q', q)
            return api<T>(`/api/${name}?${params}`)
        },
        placeholderData: keepPreviousData,
    })

export const credentialsQuery = (filters: RankingFilters) => rankingQuery<CredentialList>('credentials', filters)

export const commandsQuery = (filters: RankingFilters) => rankingQuery<CommandList>('commands', filters)

export const builtinsQuery = queryOptions({
    queryKey: ['builtins'],
    queryFn: () => api<BuiltinCommands>('/api/builtins'),
})

export const tokensQuery = queryOptions({
    queryKey: ['tokens'],
    queryFn: () => api<ApiToken[]>('/api/tokens'),
})

export const sessionQuery = (id: string) =>
    queryOptions({
        queryKey: ['sessions', 'detail', id],
        queryFn: () => api<SessionDetail>(`/api/sessions/${encodeURIComponent(id)}`),
    })

export const worldQuery = queryOptions({
    queryKey: ['world'],
    queryFn: () => api<World>('/world.json'),
    staleTime: Infinity,
    gcTime: Infinity,
})

export const settingsQuery = queryOptions({
    queryKey: ['settings'],
    queryFn: () => api<Settings>('/api/settings'),
})

export const serverQuery = queryOptions({
    queryKey: ['server'],
    queryFn: () => api<ServerInfo>('/api/server'),
})
