import {useEffect, useState} from 'react'
import {Button, Card, Checkbox, Group, Pagination, Pill, Select, Stack, Text, TextInput} from '@mantine/core'
import {useDebouncedValue} from '@mantine/hooks'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute, useNavigate} from '@tanstack/react-router'

import {PAGE_SIZE, sessionCountriesQuery, type SessionFilters, sessionsQuery} from '../api/queries'
import {PageHeader} from '../components/PageHeader'
import {pageSizes, PageSizeSelect} from '../components/PageSizeSelect'
import {QueryState} from '../components/QueryState'
import {SessionsTable} from '../components/SessionsTable'
import {num} from '../lib/format'

const SORTS = [
    {value: 'newest', label: 'Newest first'},
    {value: 'oldest', label: 'Oldest first'},
    {value: 'longest', label: 'Longest'},
    {value: 'commands', label: 'Most commands'},
    {value: 'logins', label: 'Most login attempts'},
]
const SINCE = [
    {value: '24h', label: 'Last 24 hours'},
    {value: '7d', label: 'Last 7 days'},
    {value: '30d', label: 'Last 30 days'},
    {value: '1y', label: 'Last year'},
]
const ACTIVITY = [
    {value: 'none', label: 'Connection only'},
    {value: 'logins', label: 'Tried to log in'},
    {value: 'commands', label: 'Ran commands'},
]
const DURATIONS = [
    {value: '0-10', label: 'Under 10 seconds'},
    {value: '10-60', label: '10 seconds to 1 minute'},
    {value: '60-300', label: '1 to 5 minutes'},
    {value: '300-', label: 'Over 5 minutes'},
]

const oneOf = (options: { value: string }[], value: unknown) =>
    options.find((o) => o.value === value)?.value
// the router parses "1234" in the URL as a number, so coerce text fields back
const text = (value: unknown) => (value ? String(value) : undefined)

export const Route = createFileRoute('/sessions/')({
    validateSearch: (search: Record<string, unknown>): SessionFilters => ({
        page: Number(search.page) > 1 ? Math.floor(Number(search.page)) : undefined,
        size: Number(search.size) !== PAGE_SIZE ? pageSizes(PAGE_SIZE).find((n) => n === Number(search.size)) : undefined,
        ip: text(search.ip),
        text: text(search.text),
        country: text(search.country),
        since: oneOf(SINCE, search.since),
        activity: oneOf(ACTIVITY, search.activity),
        dur: oneOf(DURATIONS, search.dur),
        sort: oneOf(SORTS, search.sort),
        active: search.active === true || search.active === 'true' ? true : undefined,
        hassh: text(search.hassh),
        client: text(search.client),
        pubkey: text(search.pubkey),
    }),
    loaderDeps: ({search}) => search,
    loader: ({context, deps}) => {
        void context.queryClient.prefetchQuery(sessionsQuery(deps))
    },
    component: SessionsPage,
})

function SessionsPage() {
    const search = Route.useSearch()
    const navigate = useNavigate({from: Route.fullPath})
    const query = useQuery(sessionsQuery(search))
    const countries = useQuery(sessionCountriesQuery)

    // changing any filter returns to the first page
    const update = (changes: Partial<SessionFilters>) =>
        void navigate({search: (prev) => ({...prev, page: undefined, ...changes})})

    const [ip, setIp] = useState(search.ip ?? '')
    const [words, setWords] = useState(search.text ?? '')
    const [debouncedIp] = useDebouncedValue(ip.trim(), 300)
    const [debouncedWords] = useDebouncedValue(words.trim(), 350)

    useEffect(() => {
        document.title = 'Sessions · SSH Honey'
    }, [])
    useEffect(() => {
        if (debouncedIp !== (search.ip ?? '')) update({ip: debouncedIp || undefined})
    }, [debouncedIp])
    useEffect(() => {
        if (debouncedWords !== (search.text ?? '')) update({text: debouncedWords || undefined})
    }, [debouncedWords])
    // keep the fields in step with back/forward navigation and "Clear filters"
    useEffect(() => setIp(search.ip ?? ''), [search.ip])
    useEffect(() => setWords(search.text ?? ''), [search.text])

    const chips = (
        [
            ['hassh', 'Fingerprint', search.hassh?.slice(0, 12)],
            ['client', 'Client', search.client?.replace(/^SSH-2\.0-/, '')],
            ['pubkey', 'Key', search.pubkey?.split(' ')[1]?.slice(0, 19)],
        ] as const
    ).filter(([key]) => search[key])
    const {page, size, sort, ...filters} = search
    const filtered = Object.values(filters).some(Boolean)

    const countryOptions = (countries.data ?? []).map((c) => ({value: c.code, label: `${c.name} (${num(c.sessions)})`}))
    if (search.country && !countryOptions.some((c) => c.value === search.country))
        countryOptions.push({value: search.country, label: search.country === '??' ? 'Unknown' : search.country})

    const choose = (key: keyof SessionFilters, data: { value: string; label: string }[], label: string, placeholder: string) => (
        <Select label={label} placeholder={placeholder} data={data} clearable searchable={key === 'country'}
                value={(search[key] as string | undefined) ?? null}
                onChange={(value) => update({[key]: value ?? undefined})}/>
    )

    return (
        <>
            <PageHeader title="Sessions"
                        description="Every connection. Filter by where it came from, when, how long it lasted and what it did."/>
            <Card>
                <Stack>
                    <Group align="flex-end">
                        <TextInput label="Source IP" placeholder="203.0.113.7" value={ip}
                                   onChange={(e) => setIp(e.currentTarget.value)}/>
                        <TextInput label="Search" placeholder="Username, password or command" miw={280} value={words}
                                   onChange={(e) => setWords(e.currentTarget.value)}/>
                    </Group>
                    <Group align="flex-end">
                        {choose('country', countryOptions, 'Country', 'All countries')}
                        {choose('since', SINCE, 'When', 'Any time')}
                        {choose('activity', ACTIVITY, 'Activity', 'Any activity')}
                        {choose('dur', DURATIONS, 'Duration', 'Any length')}
                        <Select label="Sort by" data={SORTS} allowDeselect={false} value={sort ?? 'newest'}
                                onChange={(value) => update({sort: value && value !== 'newest' ? value : undefined})}/>
                        <Checkbox label="Still connected" mb={8} checked={!!search.active}
                                  onChange={(e) => update({active: e.currentTarget.checked || undefined})}/>
                        {chips.map(([key, label, value]) => (
                            <Pill key={key} withRemoveButton size="lg" mb={6}
                                  onRemove={() => update({[key]: undefined})}
                                  removeButtonProps={{'aria-label': `Remove ${label} filter`}}>
                                {label}: <Text span inherit ff="monospace">{value}…</Text>
                            </Pill>
                        ))}
                        {(filtered || sort) && (
                            <Button variant="default" onClick={() => void navigate({search: {size}})}>
                                Clear filters
                            </Button>
                        )}
                    </Group>
                    <QueryState query={query}>
                        {({sessions, total}) => (
                            <>
                                <SessionsTable sessions={sessions} empty={filtered ? 'No sessions match these filters.' : 'No sessions yet.'}/>
                                <Group justify="space-between">
                                    <Text size="xs" c="dimmed" role="status">
                                        {num(total)} session{total === 1 ? '' : 's'}{filtered ? ' match' : ''}
                                    </Text>
                                    <Group>
                                        <PageSizeSelect value={size ?? PAGE_SIZE} defaultSize={PAGE_SIZE}
                                                        onChange={(next) => update({size: next === PAGE_SIZE ? undefined : next})}/>
                                        <Pagination
                                            total={Math.ceil(total / (size ?? PAGE_SIZE))}
                                            value={page ?? 1}
                                            onChange={(next) => void navigate({
                                                search: (prev) => ({...prev, page: next > 1 ? next : undefined}),
                                            })}
                                            hideWithOnePage
                                        />
                                    </Group>
                                </Group>
                            </>
                        )}
                    </QueryState>
                </Stack>
            </Card>
        </>
    )
}
