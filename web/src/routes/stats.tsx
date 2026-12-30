import {useEffect} from 'react'
import {Card, Grid, SimpleGrid, Stack, Text} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute, useNavigate} from '@tanstack/react-router'

import {statsDetailQuery} from '../api/queries'
import type {Ranked} from '../api/types'
import {PageHeader} from '../components/PageHeader'
import {PeriodControl} from '../components/PeriodControl'
import {QueryState} from '../components/QueryState'
import {RankList} from '../components/RankList'
import {SectionCard} from '../components/SectionCard'
import {num, validatePeriod} from '../lib/format'

export const Route = createFileRoute('/stats')({
    validateSearch: validatePeriod,
    loaderDeps: ({search}) => ({period: search.period ?? '24h'}),
    loader: ({context, deps}) => {
        void context.queryClient.prefetchQuery(statsDetailQuery(deps.period))
    },
    component: StatsPage,
})

const toItems = (rows: Ranked[]) => rows.map((r) => ({key: r.name, label: r.name, value: r.n}))

function Figure({label, value}: { label: string; value: string }) {
    return (
        <Card>
            <Text size="xs" fw={600} c="dimmed">
                {label}
            </Text>
            <Text fz={24} fw={700} ff="monospace">
                {value}
            </Text>
        </Card>
    )
}

function StatsPage() {
    const {period = '24h'} = Route.useSearch()
    const navigate = useNavigate({from: Route.fullPath})
    const query = useQuery(statsDetailQuery(period))

    useEffect(() => {
        document.title = 'Statistics · SSH Honey'
    }, [])

    return (
        <>
            <PageHeader title="Statistics" description="What visitors do once they connect.">
                <PeriodControl value={period} onChange={(p) => void navigate({search: {period: p}, replace: true})}/>
            </PageHeader>
            <QueryState query={query}>
                {({funnel, engagement, top, ports}) => (
                    <Stack>
                        <SimpleGrid cols={{base: 1, xs: 2, md: 4}}>
                            <Figure label="Sessions" value={num(funnel.sessions)}/>
                            <Figure label="Tried to log in" value={num(funnel.logins)}/>
                            <Figure label="Ran a command" value={num(funnel.commands)}/>
                            <Figure label="Returning sources"
                                    value={`${num(engagement.returning)} of ${num(engagement.sources)}`}/>
                            <Figure label="Average session" value={`${Math.round(engagement.average_seconds)}s`}/>
                            <Figure label="Longest session" value={`${Math.round(engagement.longest_seconds)}s`}/>
                        </SimpleGrid>
                        <Grid>
                            {[...Object.entries(top), ['Ports', ports] as const].map(([title, rows]) => (
                                <Grid.Col key={title} span={{base: 12, sm: 6, md: 4}}>
                                    <SectionCard title={title} h="100%">
                                        <RankList items={toItems(rows)}/>
                                    </SectionCard>
                                </Grid.Col>
                            ))}
                        </Grid>
                    </Stack>
                )}
            </QueryState>
        </>
    )
}
