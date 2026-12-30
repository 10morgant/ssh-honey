import {useEffect} from 'react'
import {Anchor, Grid, SimpleGrid, Text} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute, Link, useNavigate} from '@tanstack/react-router'

import {statsQuery} from '../api/queries'
import {ActivityFeed} from '../components/ActivityFeed'
import {ConnectionsChart} from '../components/ConnectionsChart'
import {KpiCard} from '../components/KpiCard'
import {PageHeader} from '../components/PageHeader'
import {PeriodControl} from '../components/PeriodControl'
import {QueryState} from '../components/QueryState'
import {RankList} from '../components/RankList'
import {SectionCard} from '../components/SectionCard'
import {SessionsTable} from '../components/SessionsTable'
import {WorldMap} from '../components/WorldMap'
import {flag, num, validatePeriod} from '../lib/format'

export const Route = createFileRoute('/')({
    validateSearch: validatePeriod,
    loaderDeps: ({search}) => ({period: search.period ?? '24h'}),
    loader: ({context, deps}) => {
        void context.queryClient.prefetchQuery(statsQuery(deps.period))
    },
    component: Overview,
})

function Overview() {
    const {period = '24h'} = Route.useSearch()
    const navigate = useNavigate({from: Route.fullPath})
    const query = useQuery(statsQuery(period))

    useEffect(() => {
        document.title = 'Overview · SSH Honey'
    }, [])

    const showCountry = (country: string) => void navigate({to: '/map', search: {period, country}})

    return (
        <>
            <PageHeader title="Overview" description="Unsolicited SSH activity on this honeypot.">
                <PeriodControl value={period} onChange={(p) => void navigate({search: {period: p}, replace: true})}/>
            </PageHeader>
            <QueryState query={query}>
                {(stats) => {
                    const {summary, previous, coverage, geo} = stats
                    const kpi = (label: string, key: keyof typeof summary, extra?: {
                        primary: boolean;
                        trend: number[]
                    }) => (
                        <KpiCard label={label} value={summary[key]} before={previous[key]}
                                 comparable={previous.comparable} period={period} {...extra} />
                    )
                    const partial = coverage.start > coverage.requested_start + 60

                    return (
                        <Grid>
                            <Grid.Col span={12}>
                                <SimpleGrid cols={{base: 1, xs: 2, md: 4}}
                                            style={{'--sg-cols-md': '1.5fr 1fr 1fr 1fr'}}>
                                    {kpi('Connections', 'connections', {
                                        primary: true,
                                        trend: stats.timeline.map((t) => t.connections)
                                    })}
                                    {kpi('Unique source IPs', 'sources')}
                                    {kpi('Login attempts', 'logins')}
                                    {kpi('Commands run', 'commands')}
                                </SimpleGrid>
                            </Grid.Col>

                            <Grid.Col span={{base: 12, md: 8}}>
                                <SectionCard
                                    h="100%"
                                    title="Connections over time"
                                    aside={
                                        <Anchor component={Link} to="/stats" size="xs">
                                            All statistics →
                                        </Anchor>
                                    }
                                >
                                    <ConnectionsChart stats={stats} period={period}/>
                                    <Text size="xs" c="dimmed" mt="sm">
                                        {partial
                                            ? `Only ${coverage.retention_days} days of history are retained, so earlier buckets are empty.`
                                            : 'Full period available.'}
                                    </Text>
                                </SectionCard>
                            </Grid.Col>
                            <Grid.Col span={{base: 12, md: 4}}>
                                <SectionCard
                                    h="100%"
                                    title="Live activity"
                                    aside={
                                        <Text size="xs" c="dimmed">
                                            newest first
                                        </Text>
                                    }
                                >
                                    <ActivityFeed events={stats.recent.slice(0, 8)}/>
                                </SectionCard>
                            </Grid.Col>

                            <Grid.Col span={{base: 12, md: 8}}>
                                <SectionCard
                                    h="100%"
                                    title="Where connections come from"
                                    aside={
                                        <Anchor component={Link} to="/map" size="xs">
                                            Open map →
                                        </Anchor>
                                    }
                                >
                                    <WorldMap countries={geo.countries} places={geo.places} onSelect={showCountry}/>
                                    {!geo.database.available && (
                                        <Text size="xs" c="dimmed" mt="sm">
                                            No GeoIP database. Run python download_dbs.py to locate sources.
                                        </Text>
                                    )}
                                </SectionCard>
                            </Grid.Col>
                            <Grid.Col span={{base: 12, md: 4}}>
                                <SectionCard
                                    h="100%"
                                    title="Top countries"
                                    aside={
                                        <Anchor component={Link} to="/map" size="xs">
                                            All →
                                        </Anchor>
                                    }
                                >
                                    <RankList
                                        empty="No located connections."
                                        items={geo.countries.slice(0, 6).map((c) => ({
                                            key: c.code,
                                            value: c.connections,
                                            label: (
                                                <Anchor renderRoot={(props) => <Link {...props} to="/map" search={{
                                                    period,
                                                    country: c.code
                                                }}/>} inherit c="inherit">
                                                    {flag(c.code)} {c.name}
                                                </Anchor>
                                            ),
                                        }))}
                                    />
                                    <Text size="xs" c="dimmed" mt="md">
                                        {geo.unlocated ? `${num(geo.unlocated)} connections could not be located. ` : ''}
                                        {geo.database.attribution}
                                    </Text>
                                </SectionCard>
                            </Grid.Col>

                            <Grid.Col span={12}>
                                <SectionCard
                                    title="Latest sessions"
                                    aside={
                                        <Anchor component={Link} to="/sessions" size="xs">
                                            View all →
                                        </Anchor>
                                    }
                                >
                                    <SessionsTable sessions={stats.sessions.slice(0, 6)}/>
                                </SectionCard>
                            </Grid.Col>
                        </Grid>
                    )
                }}
            </QueryState>
        </>
    )
}
