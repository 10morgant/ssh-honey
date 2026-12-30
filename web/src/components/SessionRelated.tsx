import type {ReactNode} from 'react'
import {Alert, Anchor, Box, Collapse, SimpleGrid, Stack, Text, UnstyledButton} from '@mantine/core'
import {useDisclosure} from '@mantine/hooks'
import {Link} from '@tanstack/react-router'

import type {RelatedGroup, SessionDetail} from '../api/types'
import {dateTime, num} from '../lib/format'
import {SectionCard} from './SectionCard'

type Key = 'ip' | 'hassh' | 'client'

function Group3({title, group, filter, note}: {
    title: string
    group: RelatedGroup | null
    filter: { key: Key; value: string | null }
    note?: ReactNode
}) {
    let body: ReactNode
    if (!group) body = <Text size="sm" c="dimmed">Nothing to compare: the client disconnected before sending it.</Text>
    else if (!group.sessions) body = <Text size="sm" c="dimmed">No other sessions.</Text>
    else {
        const seen = group.first_seen === group.last_seen
            ? dateTime(group.first_seen) : `${dateTime(group.first_seen)} – ${dateTime(group.last_seen)}`
        body = (
            <>
                <Text size="sm">
                    <b>{num(group.sessions)} other session{group.sessions === 1 ? '' : 's'}</b>
                    {filter.key !== 'ip' && ` from ${num(group.ips)} IP${group.ips === 1 ? '' : 's'}`}, {seen}.{' '}
                    <Anchor renderRoot={(props) => <Link {...props} to="/sessions" search={{[filter.key]: filter.value ?? undefined}}/>}
                            size="sm">
                        View all
                    </Anchor>
                </Text>
                {note}
                <Stack gap={2} mt="xs">
                    {group.recent.map((x) => (
                        <Anchor key={x.id} renderRoot={(props) => <Link {...props} to="/sessions/$sessionId"
                                                                       params={{sessionId: String(x.id)}}/>}
                                size="xs" ff="monospace" c="dimmed">
                            • #{x.id} · {x.ip} · {dateTime(x.started)}
                        </Anchor>
                    ))}
                </Stack>
            </>
        )
    }
    return (
        <Box>
            <Text fw={600} size="xs" c="dimmed" mb={4}>{title}</Text>
            {body}
        </Box>
    )
}

export function SessionRelated({detail}: { detail: SessionDetail }) {
    const {session: s, related: r} = detail
    const [open, {toggle}] = useDisclosure(false)
    const fp = r.fingerprint
    const clients = r.hassh?.clients ?? []
    const banners = clients.length > 1 && (
        <Alert color="yellow" mt="xs" p="xs">
            This fingerprint has used {clients.length} different client strings: {clients.map((c) => c.name).join(', ')}.
            The banner is being faked; the fingerprint is the honest signal.
        </Alert>
    )
    return (
        <SectionCard title="Seen before?">
            <Text size="sm" mb="md">
                Bots rotate IPs and fake banners, but the HASSH fingerprint (the algorithm lists their SSH library
                offers) usually stays the same. Matching it links one actor across addresses.
            </Text>
            <SimpleGrid cols={{base: 1, md: 3}}>
                <Group3 title="Same IP" group={r.ip} filter={{key: 'ip', value: s.ip}}/>
                <Group3 title="Same fingerprint" group={r.hassh} filter={{key: 'hassh', value: s.hassh}}
                        note={banners}/>
                <Group3 title="Same client string" group={r.client} filter={{key: 'client', value: s.client}}/>
            </SimpleGrid>
            {fp && (
                <Box mt="md" pt="sm" style={{borderTop: '1px solid var(--sh-border)'}}>
                    <UnstyledButton onClick={toggle} fz="xs" fw={600}>
                        {open ? '▾' : '▸'} What makes up this fingerprint
                    </UnstyledButton>
                    <Collapse expanded={open}>
                        <Stack gap={4} mt="xs">
                            {([
                                ['Key exchange', fp.kex], ['Ciphers', fp.enc], ['MACs', fp.mac],
                                ['Compression', fp.cmp], ['Host key types', fp.host_key_algs],
                            ] as const).map(([label, value]) => (
                                <Text key={label} size="xs">
                                    <b>{label}: </b>
                                    <Text span ff="monospace" inherit style={{overflowWrap: 'anywhere'}}>
                                        {value || '(none)'}
                                    </Text>
                                </Text>
                            ))}
                        </Stack>
                    </Collapse>
                </Box>
            )}
        </SectionCard>
    )
}
