import {Alert, Button, CopyButton, Group, Stack, Table, Text, TextInput} from '@mantine/core'
import {useForm} from '@mantine/form'
import {modals} from '@mantine/modals'
import {useMutation, useQuery, useQueryClient} from '@tanstack/react-query'

import {api, post} from '../api/client'
import {tokensQuery} from '../api/queries'
import type {ApiToken} from '../api/types'
import {dateTime} from '../lib/format'
import {QueryState} from './QueryState'
import {SectionCard} from './SectionCard'

export function ApiTokens() {
    const queryClient = useQueryClient()
    const query = useQuery(tokensQuery)
    const form = useForm({
        initialValues: {name: ''},
        validate: {name: (v) => (v.trim() ? (v.trim().length > 64 ? 'At most 64 characters' : null) : 'Required')},
    })

    const create = useMutation({
        mutationFn: (name: string) => post<{ id: number; name: string; token: string }>('/api/tokens', {name}),
        onSuccess: () => {
            form.reset()
            return queryClient.invalidateQueries({queryKey: tokensQuery.queryKey})
        },
    })
    const revoke = useMutation({
        mutationFn: (id: number) => api<ApiToken[]>(`/api/tokens/${id}`, {method: 'DELETE'}),
        onSuccess: (tokens) => queryClient.setQueryData(tokensQuery.queryKey, tokens),
    })

    const confirmRevoke = (token: ApiToken) =>
        modals.openConfirmModal({
            title: `Revoke “${token.name}”?`,
            children: <Text size="sm">Scripts using this token will stop working immediately.</Text>,
            labels: {confirm: 'Revoke', cancel: 'Cancel'},
            confirmProps: {color: 'red'},
            onConfirm: () => revoke.mutate(token.id),
        })

    return (
        <SectionCard title="API tokens">
            <Stack>
                <Text size="xs" c="dimmed">
                    Scripts can call the API with an <code>Authorization: Bearer</code> header. Tokens have full
                    access, except that they cannot manage tokens. Each token is shown once, when it is created.
                </Text>
                <QueryState query={query}>
                    {(tokens) =>
                        tokens.length ? (
                            <Table.ScrollContainer minWidth={500}>
                                <Table>
                                    <Table.Thead>
                                        <Table.Tr>
                                            <Table.Th>Name</Table.Th>
                                            <Table.Th>Created</Table.Th>
                                            <Table.Th>Last used</Table.Th>
                                            <Table.Th/>
                                        </Table.Tr>
                                    </Table.Thead>
                                    <Table.Tbody>
                                        {tokens.map((t) => (
                                            <Table.Tr key={t.id}>
                                                <Table.Td>{t.name}</Table.Td>
                                                <Table.Td fz="xs">{dateTime(t.created)}</Table.Td>
                                                <Table.Td fz="xs">{t.last_used ? dateTime(t.last_used) : 'Never'}</Table.Td>
                                                <Table.Td ta="right">
                                                    <Button size="xs" variant="light" color="red"
                                                            aria-label={`Revoke ${t.name}`}
                                                            onClick={() => confirmRevoke(t)}>
                                                        Revoke
                                                    </Button>
                                                </Table.Td>
                                            </Table.Tr>
                                        ))}
                                    </Table.Tbody>
                                </Table>
                            </Table.ScrollContainer>
                        ) : (
                            <Text c="dimmed">No tokens yet.</Text>
                        )
                    }
                </QueryState>
                <form onSubmit={form.onSubmit(({name}) => create.mutate(name.trim()))}>
                    <Group align="flex-start">
                        <TextInput aria-label="Token name" placeholder="What it is for" maxLength={64}
                                   {...form.getInputProps('name')} />
                        <Button type="submit" variant="default" loading={create.isPending}>Create token</Button>
                    </Group>
                </form>
                {create.isError && <Alert color="red">{create.error.message}</Alert>}
                {revoke.isError && <Alert color="red">{revoke.error.message}</Alert>}
                {create.data && (
                    <Alert color="teal" title={`Token “${create.data.name}” created. Copy it now; it will not be shown again.`}>
                        <Group wrap="nowrap">
                            <Text ff="monospace" size="xs" style={{wordBreak: 'break-all'}}>{create.data.token}</Text>
                            <CopyButton value={create.data.token}>
                                {({copied, copy}) => (
                                    <Button size="xs" variant="default" onClick={copy}>{copied ? 'Copied' : 'Copy'}</Button>
                                )}
                            </CopyButton>
                        </Group>
                    </Alert>
                )}
            </Stack>
        </SectionCard>
    )
}
