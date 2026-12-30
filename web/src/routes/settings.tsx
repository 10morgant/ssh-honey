import {useEffect} from 'react'
import {Box} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'
import {createFileRoute} from '@tanstack/react-router'

import {serverQuery, settingsQuery, tokensQuery} from '../api/queries'
import {ApiTokens} from '../components/ApiTokens'
import {PageHeader} from '../components/PageHeader'
import {QueryState} from '../components/QueryState'
import {SettingsForm} from '../components/SettingsForm'

export const Route = createFileRoute('/settings')({
    loader: ({context}) => {
        void context.queryClient.prefetchQuery(serverQuery)
        void context.queryClient.prefetchQuery(settingsQuery)
        void context.queryClient.prefetchQuery(tokensQuery)
    },
    component: SettingsPage,
})

function SettingsPage() {
    const server = useQuery(serverQuery)
    const settings = useQuery(settingsQuery)

    useEffect(() => {
        document.title = 'Settings · SSH Honey'
    }, [])

    return (
        <>
            <PageHeader title="Settings" description="Change how the honeypot presents itself and behaves."/>
            <QueryState query={settings}>
                {(values) => <QueryState query={server}>{(info) => <SettingsForm settings={values}
                                                                                 server={info}/>}</QueryState>}
            </QueryState>
            {/* the bottom padding keeps the last card clear of the floating save bar */}
            <Box mt="md" pb={80}>
                <ApiTokens/>
            </Box>
        </>
    )
}
