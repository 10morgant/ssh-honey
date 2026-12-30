import {useEffect} from 'react'
import {Grid, Stack} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute, useNavigate} from '@tanstack/react-router'

import {statsDetailQuery} from '../api/queries'
import {PageHeader} from '../components/PageHeader'
import {PeriodControl} from '../components/PeriodControl'
import {QueryState} from '../components/QueryState'
import {RankList} from '../components/RankList'
import {CredentialsTable} from '../components/CredentialsTable'
import {SectionCard} from '../components/SectionCard'
import {validatePeriod} from '../lib/format'

export const Route = createFileRoute('/credentials')({
    validateSearch: validatePeriod,
    loaderDeps: ({search}) => ({period: search.period ?? '24h'}),
    loader: ({context, deps}) => {
        void context.queryClient.prefetchQuery(statsDetailQuery(deps.period))
    },
    component: CredentialsPage,
})

function CredentialsPage() {
    const {period = '24h'} = Route.useSearch()
    const navigate = useNavigate({from: Route.fullPath})
    const query = useQuery(statsDetailQuery(period))

    useEffect(() => {
        document.title = 'Credentials · SSH Honey'
    }, [])

    return (
        <Stack>
            <PageHeader title="Credentials" description="What visitors tried to log in with. The time range applies to the top lists.">
                <PeriodControl value={period} onChange={(p) => void navigate({search: {period: p}, replace: true})}/>
            </PageHeader>
            <QueryState query={query}>
                {({top, pairs}) => (
                    <Grid>
                        {(
                            [
                                ['Usernames', top.Usernames],
                                ['Passwords', top.Passwords],
                                ['Username / password pairs', pairs],
                            ] as const
                        ).map(([title, rows]) => (
                            <Grid.Col key={title} span={{base: 12, md: 4}}>
                                <SectionCard title={title} h="100%">
                                    <RankList items={rows.map((r) => ({
                                        key: r.name,
                                        label: r.name || '(blank)',
                                        value: r.n
                                    }))}/>
                                </SectionCard>
                            </Grid.Col>
                        ))}
                    </Grid>
                )}
            </QueryState>
            <CredentialsTable/>
        </Stack>
    )
}
