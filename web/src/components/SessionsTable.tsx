import {Anchor, Badge, Table, Text} from '@mantine/core'
import {Link, useNavigate} from '@tanstack/react-router'

import type {Session} from '../api/types'
import {dateTime, duration, flag, place} from '../lib/format'

export function ActivityBadge({session: s}: { session: Session }) {
    const [color, text] = s.commands
        ? ['red', `${s.commands} command${s.commands > 1 ? 's' : ''}`]
        : s.logins
            ? ['blue', `${s.logins} login attempt${s.logins > 1 ? 's' : ''}`]
            : ['gray', 'Connection only']
    return (
        <Badge variant="dot" color={color} tt="none">
            {text}
        </Badge>
    )
}

export function SessionsTable({sessions, empty = 'No sessions.'}: { sessions: Session[]; empty?: string }) {
    const navigate = useNavigate()
    if (!sessions.length) return <Text c="dimmed">{empty}</Text>
    return (
        <Table.ScrollContainer minWidth={800}>
            <Table highlightOnHover>
                <Table.Thead>
                    <Table.Tr>
                        {['Session', 'Source IP', 'Location', 'Started', 'Duration', 'Activity', 'Client'].map((h) => (
                            <Table.Th key={h}>{h}</Table.Th>
                        ))}
                    </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                    {sessions.map((s) => (
                        <Table.Tr
                            key={s.id}
                            style={{cursor: 'pointer'}}
                            onClick={() => navigate({to: '/sessions/$sessionId', params: {sessionId: String(s.id)}})}
                        >
                            <Table.Td>
                                <Anchor
                                    renderRoot={(props) => <Link {...props} to="/sessions/$sessionId"
                                                                 params={{sessionId: String(s.id)}}/>}
                                    ff="monospace"
                                    size="xs"
                                    onClick={(e) => e.stopPropagation()}
                                >
                                    #{s.id}
                                </Anchor>
                            </Table.Td>
                            <Table.Td ff="monospace" fz="xs">
                                {s.ip}
                            </Table.Td>
                            <Table.Td
                                fz="xs">{s.geo ? `${flag(s.geo.country_code)} ${place(s.geo)}` : 'Unknown'}</Table.Td>
                            <Table.Td fz="xs">{dateTime(s.started)}</Table.Td>
                            <Table.Td ff="monospace" fz="xs">
                                {duration(s)}
                            </Table.Td>
                            <Table.Td>
                                <ActivityBadge session={s}/>
                            </Table.Td>
                            <Table.Td fz="xs" c="dimmed" maw={180}>
                                <Text inherit truncate>
                                    {s.client?.replace(/^SSH-2\.0-/, '') || '—'}
                                </Text>
                            </Table.Td>
                        </Table.Tr>
                    ))}
                </Table.Tbody>
            </Table>
        </Table.ScrollContainer>
    )
}
