import {CodeHighlight} from '@mantine/code-highlight'
import {Accordion, ScrollArea, Stack, Text} from '@mantine/core'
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
                            <ScrollArea.Autosize mah={420} offsetScrollbars>
                                <Stack gap="xs">
                                    {commands.map((c) => (
                                        <CodeHighlight key={c.command} code={`$ ${c.command}\n${c.output}`}
                                                       language="zsh" radius="sm" withBorder withCopyButton={false}
                                                       styles={{code: {whiteSpace: 'pre-wrap', wordBreak: 'break-all'}}}/>
                                    ))}
                                </Stack>
                            </ScrollArea.Autosize>
                        )}
                    </QueryState>
                </Accordion.Panel>
            </Accordion.Item>
        </Accordion>
    )
}
