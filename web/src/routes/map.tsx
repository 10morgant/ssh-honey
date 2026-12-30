import {useEffect} from 'react'
import {Anchor, CloseButton, Grid, Text} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute, Link, useNavigate} from '@tanstack/react-router'

import {sessionsQuery, statsQuery} from '../api/queries'
import type {Period} from '../api/types'
import {PageHeader} from '../components/PageHeader'
import {PeriodControl} from '../components/PeriodControl'
import {QueryState} from '../components/QueryState'
import {RankList} from '../components/RankList'
import {SectionCard} from '../components/SectionCard'
import {SessionsTable} from '../components/SessionsTable'
import {WorldMap} from '../components/WorldMap'
import {flag, validatePeriod} from '../lib/format'

export const Route = createFileRoute('/map')({
    validateSearch: (search: Record<string, unknown>): { period?: Period; country?: string } => ({
        ...validatePeriod(search),
        country: typeof search.country === 'string' && search.country ? search.country : undefined,
    }),
    loaderDeps: ({search}) => ({period: search.period ?? '24h'}),
    loader: ({context, deps}) => {
        void context.queryClient.prefetchQuery(statsQuery(deps.period))
    },
    component: MapPage,
})

function MapPage() {
    const {period = '24h', country} = Route.useSearch()
    const navigate = useNavigate({from: Route.fullPath})
    const query = useQuery(statsQuery(period))
    const sessions = useQuery({...sessionsQuery({country}), enabled: !!country})

    useEffect(() => {
        document.title = 'Map · SSH Honey'
    }, [])

    const select = (code?: string) => void navigate({search: {period, country: code}, replace: true})

    return (
        <>
            <PageHeader title="Map" description="Where connections come from. Scroll to zoom, drag to pan, select a country for its latest sessions.">
                <PeriodControl value={period}
                               onChange={(p) => void navigate({search: {period: p, country}, replace: true})}/>
            </PageHeader>
            <QueryState query={query}>
                {({geo}) => (
                    <Grid>
                        <Grid.Col span={{base: 12, md: 9}}>
                            <SectionCard title="World">
                                <WorldMap countries={geo.countries} places={geo.places} selected={country} interactive
                                          onSelect={select}/>
                                <Text size="xs" c="dimmed" mt="sm">
                                    {geo.database.available ? geo.database.attribution : 'No GeoIP database. Run python download_dbs.py to locate sources.'}
                                </Text>
                            </SectionCard>
                        </Grid.Col>
                        <Grid.Col span={{base: 12, md: 3}}>
                            <SectionCard title="Countries" mah={600} style={{overflowY: 'auto'}}>
                                <RankList
                                    empty="No located connections."
                                    items={geo.countries.map((c) => ({
                                        key: c.code,
                                        value: c.connections,
                                        label: (
                                            <Anchor renderRoot={(props) => <Link {...props} to="/map"
                                                                                 search={{period, country: c.code}}
                                                                                 replace/>} inherit c="inherit">
                                                {flag(c.code)} {c.name}
                                            </Anchor>
                                        ),
                                    }))}
                                />
                            </SectionCard>
                        </Grid.Col>
                    </Grid>
                )}
            </QueryState>
            {country && (
                <SectionCard
                    mt="md"
                    title={`Latest sessions from ${flag(country)} ${query.data?.geo.countries.find((c) => c.code === country)?.name ?? country} (all retained history)`}
                    aside={<CloseButton aria-label="Clear country" onClick={() => select(undefined)}/>}
                >
                    <QueryState query={sessions}>{(data) => <SessionsTable sessions={data.sessions}/>}</QueryState>
                </SectionCard>
            )}
        </>
    )
}
