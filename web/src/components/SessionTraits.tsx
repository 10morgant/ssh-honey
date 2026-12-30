import {Anchor, Badge, Group, Table, Text} from '@mantine/core'
import {Link} from '@tanstack/react-router'

import type {SessionDetail} from '../api/types'
import {dateTime} from '../lib/format'
import {SectionCard} from './SectionCard'

const secs = (x: number) => (x < 1 ? `${Math.round(x * 1000)} ms` : `${x.toFixed(1)} s`)
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

type Trait = [text: string, tone?: 'ok' | 'warn']

export function traitsOf({session: s, events, keys, related}: SessionDetail): Trait[] {
    const of = (kind: string) => events.filter((e) => e.kind === kind)
    const first = (kind: string) => of(kind)[0]
    const logins = of('login')
    const attempts = events.filter((e) => e.kind === 'login' || e.kind === 'pubkey')
    const connect = first('connect')
    const gaps = attempts.slice(1).map((e, i) => e.time - attempts[i].time)
    const avgGap = gaps.length ? gaps.reduce((a, b) => a + b, 0) / gaps.length : null
    const users = [...new Set(logins.map((e) => e.username))]
    const passwords = new Set(logins.map((e) => e.data))
    const fp = related.fingerprint
    const kex = fp?.kex ?? ''
    const auth = first('auth')
    const delay = connect && attempts.length ? attempts[0].time - connect.time : null
    const requests = of('request')

    return [
        logins.length ? [`Password auth · ${plural(logins.length, 'attempt')}`] : null,
        of('pubkey').length ? [`Public-key auth · ${plural(keys.length, 'key')}`] : null,
        auth ? [`Logged in as ${auth.username} by ${auth.data}`, 'ok'] : null,
        delay !== null ? [`First attempt ${secs(delay)} after connecting`, delay < 0.5 ? 'warn' : undefined] : null,
        avgGap !== null ? [`${secs(avgGap)} between attempts${avgGap < 1 ? ' · scripted' : ''}`, avgGap < 1 ? 'warn' : undefined] : null,
        users.length > 1 ? [`${users.length} usernames: ${users.slice(0, 6).join(', ')}${users.length > 6 ? '…' : ''}`] : null,
        passwords.size > 1 ? [`${passwords.size} different passwords`] : null,
        requests.some((e) => e.data === 'shell') ? ['Interactive shell'] : null,
        requests.some((e) => e.data === 'exec') ? ['One-off command (exec)'] : null,
        s.term ? [`PTY ${s.term}`] : requests.length ? ['No PTY requested', 'warn'] : null,
        first('env') ? [`Sent environment: ${first('env').data}`] : null,
        ...of('subsystem').map((e): Trait => [`Asked for ${e.data} subsystem`]),
        ...of('forward').map((e): Trait => [`Port forward ${e.data}`, 'warn']),
        of('debug').length ? [`${plural(of('debug').length, 'debug message')}`] : null,
        kex.includes('ext-info-c') ? ['Supports ext-info (modern client)'] : null,
        kex.includes('kex-strict-c-v00@openssh.com') ? ['Strict KEX (patched for Terrapin)']
            : kex ? ['No strict KEX (old or non-OpenSSH stack)', 'warn'] : null,
        fp && /ssh-rsa/.test(fp.host_key_algs) && !/rsa-sha2/.test(fp.host_key_algs)
            ? ['Only SHA-1 RSA host keys (legacy library)', 'warn'] : null,
        fp?.cmp.includes('zlib') ? ['Offers compression'] : null,
    ].filter((t): t is Trait => !!t)
}

export function SessionTraits({detail}: { detail: SessionDetail }) {
    const traits = traitsOf(detail)
    const neg = (detail.events.find((e) => e.kind === 'negotiated')?.data ?? '').split(' ')
    return (
        <SectionCard title="Traits">
            {traits.length ? (
                <Group gap="xs">
                    {traits.map(([text, tone]) => (
                        <Badge key={text} size="lg" tt="none" fw={500} variant="outline"
                               color={tone === 'ok' ? 'green' : tone === 'warn' ? 'yellow' : 'gray'}>
                            {text}
                        </Badge>
                    ))}
                </Group>
            ) : (
                <Text c="dimmed" size="sm">Nothing beyond the connection itself.</Text>
            )}
            {neg[0] && (
                <Text size="sm" mt="sm">
                    Negotiated:{' '}
                    <Text span ff="monospace" inherit>
                        {`${neg[0]} · ${neg[1] || '?'} · ${neg[2] || '?'}${neg[3] && neg[3] !== 'none' ? ` · ${neg[3]}` : ''}`}
                    </Text>
                </Text>
            )}
            {detail.keys.length > 0 && (
                <>
                    <Text fw={600} size="sm" mt="md" mb="xs">Public keys offered</Text>
                    <Table.ScrollContainer minWidth={500}>
                        <Table>
                            <Table.Thead>
                                <Table.Tr>
                                    {['Type', 'Fingerprint', 'Seen', 'First seen'].map((t) => <Table.Th key={t}>{t}</Table.Th>)}
                                </Table.Tr>
                            </Table.Thead>
                            <Table.Tbody>
                                {detail.keys.map((k) => {
                                    const [alg, fpr] = k.key.split(' ')
                                    return (
                                        <Table.Tr key={k.key}>
                                            <Table.Td ff="monospace" fz="xs">{alg}</Table.Td>
                                            <Table.Td ff="monospace" fz="xs"
                                                      style={{overflowWrap: 'anywhere'}}>{fpr}</Table.Td>
                                            <Table.Td fz="xs">
                                                {k.sessions > 1 ? (
                                                    <Anchor renderRoot={(props) => <Link {...props} to="/sessions" search={{pubkey: k.key}}/>}
                                                            size="xs">
                                                        {plural(k.sessions, 'session')} · {plural(k.ips, 'IP')}
                                                    </Anchor>
                                                ) : <Text span c="dimmed" inherit>Only this session</Text>}
                                            </Table.Td>
                                            <Table.Td fz="xs" c="dimmed">{dateTime(k.first_seen)}</Table.Td>
                                        </Table.Tr>
                                    )
                                })}
                            </Table.Tbody>
                        </Table>
                    </Table.ScrollContainer>
                </>
            )}
        </SectionCard>
    )
}
