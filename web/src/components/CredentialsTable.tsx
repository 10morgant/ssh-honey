import {useEffect, useState} from 'react'
import {Group, Pagination, Select, Stack, Table, Text, TextInput} from '@mantine/core'
import {useDebouncedValue} from '@mantine/hooks'
import {useQuery} from '@tanstack/react-query'

import {credentialsQuery, RANKING_PAGE_SIZE} from '../api/queries'
import type {Period} from '../api/types'
import {dateTime, num} from '../lib/format'
import {PageSizeSelect} from './PageSizeSelect'
import {QueryState} from './QueryState'
import {SectionCard} from './SectionCard'

export const PERIOD_OPTIONS = [
    {value: 'all', label: 'All retained history'},
    {value: '24h', label: 'Last 24 hours'},
    {value: '30d', label: 'Last 30 days'},
    {value: '1y', label: 'Last year'},
]

const SORT_OPTIONS = [
    {value: 'count', label: 'Most attempts'},
    {value: 'ips', label: 'Most source IPs'},
    {value: 'last', label: 'Most recent'},
    {value: 'username', label: 'Username A–Z'},
    {value: 'password', label: 'Password A–Z'},
]

const show = (value: string) => value || <Text span c="dimmed" fs="italic" inherit>(blank)</Text>

/** Every username/password pair tried, with how many times it was seen. */
export function CredentialsTable() {
    const [text, setText] = useState('')
    const [q] = useDebouncedValue(text.trim(), 300)
    const [period, setPeriod] = useState<Period | 'all'>('all')
    const [sort, setSort] = useState('count')
    const [page, setPage] = useState(1)
    const [size, setSize] = useState(RANKING_PAGE_SIZE)
    const query = useQuery(credentialsQuery({page, size, q, period, sort}))

    useEffect(() => setPage(1), [q, period, sort, size])

    return (
        <SectionCard title="All username and password pairs">
            <Stack>
                <Group align="flex-end">
                    <TextInput label="Search" placeholder="Username or password" value={text} miw={240}
                               onChange={(e) => setText(e.currentTarget.value)}/>
                    <Select label="When" data={PERIOD_OPTIONS} value={period} allowDeselect={false}
                            onChange={(v) => v && setPeriod(v as Period | 'all')}/>
                    <Select label="Sort by" data={SORT_OPTIONS} value={sort} allowDeselect={false}
                            onChange={(v) => v && setSort(v)}/>
                </Group>
                <QueryState query={query}>
                    {({pairs, total, attempts}) => (
                        <>
                            {pairs.length ? (
                                <Table.ScrollContainer minWidth={640}>
                                    <Table highlightOnHover>
                                        <Table.Thead>
                                            <Table.Tr>
                                                <Table.Th>Username</Table.Th>
                                                <Table.Th>Password</Table.Th>
                                                <Table.Th ta="right">Times seen</Table.Th>
                                                <Table.Th ta="right">Source IPs</Table.Th>
                                                <Table.Th>First seen</Table.Th>
                                                <Table.Th>Last seen</Table.Th>
                                            </Table.Tr>
                                        </Table.Thead>
                                        <Table.Tbody>
                                            {pairs.map((p) => (
                                                <Table.Tr key={`${p.username}\u0000${p.password}`}>
                                                    <Table.Td ff="monospace" fz="xs">{show(p.username)}</Table.Td>
                                                    <Table.Td ff="monospace" fz="xs"
                                                              style={{wordBreak: 'break-all'}}>{show(p.password)}</Table.Td>
                                                    <Table.Td ff="monospace" fz="xs" ta="right">{num(p.n)}</Table.Td>
                                                    <Table.Td ff="monospace" fz="xs" ta="right">{num(p.ips)}</Table.Td>
                                                    <Table.Td fz="xs">{dateTime(p.first_seen)}</Table.Td>
                                                    <Table.Td fz="xs">{dateTime(p.last_seen)}</Table.Td>
                                                </Table.Tr>
                                            ))}
                                        </Table.Tbody>
                                    </Table>
                                </Table.ScrollContainer>
                            ) : (
                                <Text c="dimmed">No login attempts match.</Text>
                            )}
                            <Group justify="space-between">
                                <Text size="xs" c="dimmed" role="status">
                                    {num(total)} pairs from {num(attempts)} attempts
                                </Text>
                                <Group>
                                    <PageSizeSelect value={size} defaultSize={RANKING_PAGE_SIZE} onChange={setSize}/>
                                    <Pagination total={Math.ceil(total / size)} value={page}
                                                onChange={setPage} hideWithOnePage/>
                                </Group>
                            </Group>
                        </>
                    )}
                </QueryState>
            </Stack>
        </SectionCard>
    )
}
