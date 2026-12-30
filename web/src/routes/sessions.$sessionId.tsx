import {useEffect} from 'react'
import {CodeHighlight} from '@mantine/code-highlight'
import {Anchor, Badge, Box, Button, Group, SimpleGrid, Stack, Text} from '@mantine/core'
import {useMutation, useQuery} from '@tanstack/react-query'
import {createFileRoute, Link} from '@tanstack/react-router'

import {post} from '../api/client'
import {sessionQuery} from '../api/queries'
import type {HoneypotEvent, Settings} from '../api/types'
import {EVENT_LABELS} from '../components/ActivityFeed'
import {PageHeader} from '../components/PageHeader'
import {QueryState} from '../components/QueryState'
import {SectionCard} from '../components/SectionCard'
import {SessionRelated} from '../components/SessionRelated'
import {SessionTraits} from '../components/SessionTraits'
import {clock, dateTime, duration, flag, num, place} from '../lib/format'

export const Route = createFileRoute('/sessions/$sessionId')({
    loader: ({context, params}) => {
        void context.queryClient.prefetchQuery(sessionQuery(params.sessionId))
    },
    component: SessionPage,
})

function Fact({label, children}: { label: string; children: React.ReactNode }) {
    return (
        <Box p="md" style={{borderRight: '1px solid var(--sh-border)', borderBottom: '1px solid var(--sh-border)'}}>
            <Text component="dt" size="xs" c="dimmed">{label}</Text>
            <Text component="dd" m={0} ff="monospace" fw={600} size="sm" style={{wordBreak: 'break-word'}}>
                {children}
            </Text>
        </Box>
    )
}

function EventData({e, output}: { e: HoneypotEvent; output?: string | null }) {
    if (e.kind === 'login')
        return (
            <Text ff="monospace" fz="sm" c="dimmed">
                user <Text span inherit c="teal" fw={700}>{e.username || '(blank)'}</Text>
                {'  '}password <Text span inherit c="teal" fw={700}>{e.data || '(blank)'}</Text>
            </Text>
        )
    if (e.kind === 'command')
        return (
            <CodeHighlight code={output ? `$ ${e.data}\n${output}` : `$ ${e.data}`} language="bash"
                           radius="sm" withBorder
                           withCopyButton={false}
                           styles={{code: {whiteSpace: 'pre-wrap', wordBreak: 'break-all'}}}/>
        )
    const dim = e.kind === 'response'
    return (
        <Text ff="monospace" fz="sm" c={dim ? 'dimmed' : undefined} style={{whiteSpace: 'pre-wrap', wordBreak: 'break-all'}}>
            {e.data || (dim ? '(no output)' : '')}
        </Text>
    )
}

const DOT: Record<string, string> = {login: 'blue', command: 'red', auth: 'green', response: 'dark', forward: 'yellow'}

function BlockIp({ip}: { ip: string }) {
    const block = useMutation({
        mutationFn: async () => {
            const current = await (await fetch('/api/settings')).json() as Settings
            return post('/api/settings', {blocked_ips: [...new Set([...current.blocked_ips, ip])]})
        },
    })
    return (
        <Stack gap={4} align="flex-end">
            <Button variant="default" loading={block.isPending} disabled={block.isSuccess}
                    onClick={() => block.mutate()}>
                {block.isSuccess ? 'Blocked' : 'Block this IP'}
            </Button>
            {block.isSuccess && <Text size="xs" c="dimmed">Manage blocked IPs in Settings.</Text>}
            {block.isError && <Text size="xs" c="red">Could not block {ip}: {block.error.message}</Text>}
        </Stack>
    )
}

function SessionPage() {
    const {sessionId} = Route.useParams()
    const query = useQuery(sessionQuery(sessionId))

    useEffect(() => {
        document.title = `Session #${sessionId} · SSH Honey`
    }, [sessionId])

    return (
        <QueryState query={query}>
            {(detail) => {
                const {session: s, events} = detail
                return (
                    <Stack>
                        <Anchor renderRoot={(props) => <Link {...props} to="/sessions"/>} size="xs">← All sessions</Anchor>
                        <PageHeader title={`Session #${s.id}`} description={`From ${s.ip}`}>
                            <BlockIp ip={s.ip}/>
                        </PageHeader>
                        <SectionCard title="Details" p={0} style={{overflow: 'hidden'}}>
                            <SimpleGrid cols={{base: 2, sm: 3, lg: 4}} spacing={0} component="dl" m={0}>
                                <Fact label="Source IP">{s.ip}</Fact>
                                <Fact label="Location">{s.geo ? `${flag(s.geo.country_code)} ${place(s.geo)}` : 'Unknown'}</Fact>
                                <Fact label="Network">
                                    {s.net ? (
                                        <>
                                            {[s.net.asn ? `AS${s.net.asn}` : '', s.net.org].filter(Boolean).join(' ') || 'Unknown'}
                                            {[s.net.tor ? 'Tor exit' : null, s.net.cloud].filter(Boolean).map((t) => (
                                                <Badge key={t} ml="xs" size="xs" variant="light">{t}</Badge>
                                            ))}
                                        </>
                                    ) : 'Unknown'}
                                </Fact>
                                <Fact label="Started">{dateTime(s.started)}</Fact>
                                <Fact label="Duration">{duration(s)}</Fact>
                                <Fact label="Login attempts">{num(s.logins)}</Fact>
                                <Fact label="Commands">{num(s.commands)}</Fact>
                                <Fact label="Port">{s.port ?? 'Unknown'}</Fact>
                                <Fact label="Client">{s.client || 'Not sent'}</Fact>
                                <Fact label="Fingerprint">
                                    {s.hassh ? (
                                        <Anchor renderRoot={(props) => <Link {...props} to="/sessions" search={{hassh: s.hassh!}}/>}
                                                title={s.hassh} ff="monospace" fw={600} size="sm">
                                            {s.hassh.slice(0, 12)}
                                        </Anchor>
                                    ) : 'Unknown'}
                                </Fact>
                                <Fact label="Logged in as">{s.username || 'Never'}</Fact>
                                <Fact label="Terminal">{s.term || 'None'}</Fact>
                            </SimpleGrid>
                        </SectionCard>
                        <SessionTraits detail={detail}/>
                        <SessionRelated detail={detail}/>
                        <SectionCard title="Play by play" aside={<Text size="xs" c="dimmed">{events.length} events</Text>}>
                            {events.length ? (
                                <Stack gap={0}>
                                    {events.map((e, i) => e.kind === 'response' && events[i - 1]?.kind === 'command' ? null : (
                                        <Group key={e.id} gap="md" wrap="nowrap" align="flex-start" py={6}
                                               style={{borderTop: i && e.kind === 'request' ? '1px solid var(--sh-border)' : undefined}}>
                                            <Badge circle size="8" p={0} color={DOT[e.kind] ?? 'gray'} mt={8}
                                                   style={{flexShrink: 0}}/>
                                            <Text ff="monospace" size="xs" c="dimmed" w={64} mt={4} style={{flexShrink: 0}}>
                                                {clock(e.time)}
                                            </Text>
                                            <Text size="xs" c="dimmed" w={130} mt={4}
                                                  style={{flexShrink: 0}}>{EVENT_LABELS[e.kind] ?? e.kind}</Text>
                                            <Box flex={1} miw={0}>
                                                {/* The server logs a command's response immediately after it. */}
                                                <EventData e={e} output={events[i + 1]?.kind === 'response' ? events[i + 1].data : undefined}/>
                                            </Box>
                                        </Group>
                                    ))}
                                </Stack>
                            ) : <Text c="dimmed">No events recorded.</Text>}
                        </SectionCard>
                    </Stack>
                )
            }}
        </QueryState>
    )
}
