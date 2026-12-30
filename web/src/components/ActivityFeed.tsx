import {Box, Group, Stack, Text, UnstyledButton} from '@mantine/core'
import {Link} from '@tanstack/react-router'

import type {HoneypotEvent, RecentEvent} from '../api/types'
import {clock, flag, place} from '../lib/format'

export const EVENT_LABELS: Record<string, string> = {
    connect: 'Connected',
    disconnect: 'Disconnected',
    login: 'Login attempt',
    auth: 'Logged in',
    command: 'Command',
    response: 'Sent back',
    client: 'Client software',
    hassh: 'Client fingerprint',
    negotiated: 'Negotiated',
    pubkey: 'Public key offered',
    forward: 'Port forward',
    request: 'Requested',
    terminal: 'Terminal',
    env: 'Environment',
    subsystem: 'Subsystem',
    debug: 'Debug message',
}

export function eventText(e: HoneypotEvent) {
    if (e.kind === 'login') return `${e.username || '(blank)'} / ${e.data || '(blank)'}`
    if (e.kind === 'command') return `$ ${e.data}`
    return e.data ?? ''
}

export function ActivityFeed({events}: { events: RecentEvent[] }) {
    if (!events.length) return <Text c="dimmed">Nothing yet. Waiting for the first connection.</Text>
    return (
        <Stack gap={0}>
            {events.map((e, i) => (
                <UnstyledButton
                    key={e.id}
                    renderRoot={(props) => <Link {...props} to="/sessions/$sessionId"
                                                 params={{sessionId: String(e.session)}}/>}
                    py={8}
                    style={{borderTop: i ? '1px solid var(--sh-border)' : undefined}}
                >
                    <Group gap="sm" wrap="nowrap" align="flex-start">
                        <Text size="xs" c="dimmed" ff="monospace" w={66} style={{flexShrink: 0}}>
                            {clock(e.time)}
                        </Text>
                        <Box miw={0}>
                            <Group gap="xs" wrap="nowrap">
                                <Text size="xs" fw={600} style={{flexShrink: 0}}>
                                    {EVENT_LABELS[e.kind] ?? e.kind}
                                </Text>
                                <Text size="xs" ff="monospace" c={e.kind === 'command' ? undefined : 'dimmed'} truncate>
                                    {eventText(e)}
                                </Text>
                            </Group>
                            <Text size="xs" c="dimmed" truncate>
                                {e.geo ? `${flag(e.geo.country_code)} ${e.ip} · ${place(e.geo)}` : e.ip}
                            </Text>
                        </Box>
                    </Group>
                </UnstyledButton>
            ))}
        </Stack>
    )
}
