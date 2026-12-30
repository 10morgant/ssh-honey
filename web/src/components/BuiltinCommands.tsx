import {Accordion, Code, Table, Text} from '@mantine/core'
import {useQuery} from '@tanstack/react-query'

import {builtinsQuery} from '../api/queries'
import {QueryState} from './QueryState'

/** Commands the honeypot answers itself, with the output a visitor logged in as root would see now. */
export function BuiltinCommands() {
    const query = useQuery(builtinsQuery)
    return (
        <Accordion variant="contained" chevronPosition="left">
            <Accordion.Item value="builtins">
                <Accordion.Control>
                    Built-in commands{query.data ? ` (${query.data.commands.length})` : ''}
                </Accordion.Control>
                <Accordion.Panel>
                    <Text size="xs" c="dimmed" mb="sm">
                        Answered automatically from the hostname, kernel and time above and the username the client
                        logged in with (shown here as root). Output is what a client would see right now.
                    </Text>
                    <QueryState query={query}>
                        {({commands}) => (
                            <Table.ScrollContainer minWidth={500} mah={420}>
                                <Table verticalSpacing="xs">
                                    <Table.Thead>
                                        <Table.Tr>
                                            <Table.Th>Command</Table.Th>
                                            <Table.Th>Output</Table.Th>
                                        </Table.Tr>
                                    </Table.Thead>
                                    <Table.Tbody>
                                        {commands.map((c) => (
                                            <Table.Tr key={c.command}>
                                                <Table.Td ff="monospace" fz="xs" valign="top">{c.command}</Table.Td>
                                                <Table.Td valign="top">
                                                    <Code block fz="xs" style={{whiteSpace: 'pre-wrap'}}>{c.output}</Code>
                                                </Table.Td>
                                            </Table.Tr>
                                        ))}
                                    </Table.Tbody>
                                </Table>
                            </Table.ScrollContainer>
                        )}
                    </QueryState>
                </Accordion.Panel>
            </Accordion.Item>
        </Accordion>
    )
}
