import {useEffect, useState} from 'react'
import {Group, Pagination, Select, Stack, Table, Text, TextInput} from '@mantine/core'
import {useDebouncedValue} from '@mantine/hooks'
import {useQuery} from '@tanstack/react-query'

import {commandsQuery, RANKING_PAGE_SIZE} from '../api/queries'
import type {Period} from '../api/types'
import {dateTime, num} from '../lib/format'
import {PERIOD_OPTIONS} from './CredentialsTable'
import {PageSizeSelect} from './PageSizeSelect'
import {QueryState} from './QueryState'
import {SectionCard} from './SectionCard'
import {CodeHighlight} from "@mantine/code-highlight";

const SORT_OPTIONS = [
    {value: 'count', label: 'Most attempts'},
    {value: 'ips', label: 'Most source IPs'},
    {value: 'last', label: 'Most recent'},
    {value: 'command', label: 'Command A–Z'},
]

/** Every distinct command tried, with how many times it was seen. */
export function CommandsTable() {
    const [text, setText] = useState('')
    const [q] = useDebouncedValue(text.trim(), 300)
    const [period, setPeriod] = useState<Period | 'all'>('all')
    const [sort, setSort] = useState('count')
    const [page, setPage] = useState(1)
    const [size, setSize] = useState(RANKING_PAGE_SIZE)
    const query = useQuery(commandsQuery({page, size, q, period, sort}))

    useEffect(() => setPage(1), [q, period, sort, size])

    return (
        <SectionCard title="All commands">
            <Stack>
                <Group align="flex-end">
                    <TextInput label="Search" placeholder="Command text" value={text} miw={240}
                               onChange={(e) => setText(e.currentTarget.value)}/>
                    <Select label="When" data={PERIOD_OPTIONS} value={period} allowDeselect={false}
                            onChange={(v) => v && setPeriod(v as Period | 'all')}/>
                    <Select label="Sort by" data={SORT_OPTIONS} value={sort} allowDeselect={false}
                            onChange={(v) => v && setSort(v)}/>
                </Group>
                <QueryState query={query}>
                    {({commands, total, attempts}) => (
                        <>
                            {commands.length ? (
                                <Table.ScrollContainer minWidth={640}>
                                    <Table highlightOnHover>
                                        <Table.Thead>
                                            <Table.Tr>
                                                <Table.Th>Command</Table.Th>
                                                <Table.Th ta="right">Times seen</Table.Th>
                                                <Table.Th ta="right">Source IPs</Table.Th>
                                                <Table.Th>First seen</Table.Th>
                                                <Table.Th>Last seen</Table.Th>
                                            </Table.Tr>
                                        </Table.Thead>
                                        <Table.Tbody>
                                            {commands.map((c) => (
                                                <Table.Tr key={c.command}>
                                                    <Table.Td ff="monospace" fz="xs" w="55%"
                                                              style={{whiteSpace: 'pre-wrap', wordBreak: 'break-all'}}>
                                                        {/*{c.command || <Text span c="dimmed" fs="italic" inherit>(blank)</Text>}*/}
                                                        <CodeHighlight code={c.command || '(blank)'} language="zsh"
                                                                       radius="sm" withBorder
                                                                       withCopyButton={false}
                                                                       styles={{
                                                                           code: {
                                                                               whiteSpace: 'pre-wrap',
                                                                               wordBreak: 'break-all'
                                                                           }
                                                                       }}/>
                                                    </Table.Td>
                                                    <Table.Td ff="monospace" fz="xs" ta="right">{num(c.n)}</Table.Td>
                                                    <Table.Td ff="monospace" fz="xs" ta="right">{num(c.ips)}</Table.Td>
                                                    <Table.Td fz="xs">{dateTime(c.first_seen)}</Table.Td>
                                                    <Table.Td fz="xs">{dateTime(c.last_seen)}</Table.Td>
                                                </Table.Tr>
                                            ))}
                                        </Table.Tbody>
                                    </Table>
                                </Table.ScrollContainer>
                            ) : (
                                <Text c="dimmed">No commands match.</Text>
                            )}
                            <Group justify="space-between">
                                <Text size="xs" c="dimmed" role="status">
                                    {num(total)} unique commands from {num(attempts)} attempts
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
