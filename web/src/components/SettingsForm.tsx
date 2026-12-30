import {useEffect} from 'react'
import {
    ActionIcon,
    Affix,
    Alert,
    Button,
    Card,
    Fieldset,
    Group,
    MultiSelect,
    NumberInput,
    Select,
    SimpleGrid,
    Stack,
    Switch,
    Text,
    Textarea,
    TextInput,
} from '@mantine/core'
import {useForm} from '@mantine/form'
import {modals} from '@mantine/modals'
import {IconTrash} from '@tabler/icons-react'
import {useMutation, useQueryClient} from '@tanstack/react-query'

import {post} from '../api/client'
import {serverQuery, settingsQuery} from '../api/queries'
import type {ServerInfo, Settings} from '../api/types'
import {useUnsavedChanges} from '../hooks/useUnsavedChanges'
import type {SettingsValues} from '../lib/settingsForm'
import {changedSettings, toValues} from '../lib/settingsForm'
import {BuiltinCommands} from './BuiltinCommands'
import {SectionCard} from './SectionCard'

const AUTH_MODES = {
    attempt: ['Accept on attempt number', 'Accept the password on a fixed attempt number.'],
    random: ['Accept after a random number of attempts', 'Accept on a random attempt between the two numbers (hardest to fingerprint).'],
    list: ['Accept only listed users and passwords', 'Accept only the users and passwords listed below.'],
    none: ['Refuse everything', 'Refuse every login. Credentials are still recorded.'],
}

// same limits as LIMITS in main.py
const NUMBERS = {
    login_timeout: [1, 600],
    accept_after: [1, 100],
    accept_after_max: [1, 100],
    max_auth_tries: [1, 100],
    auth_delay_ms: [0, 30000],
    idle_timeout: [1, 86400],
    session_seconds: [1, 86400],
    max_commands: [1, 10000],
    max_sessions: [1, 10000],
    max_sessions_per_ip: [1, 10000],
    retention_days: [1, 3650],
} as const

const numberRules = Object.fromEntries(
    Object.entries(NUMBERS).map(([key, [min, max]]) => [
        key,
        (v: unknown) => (typeof v === 'number' && v >= min && v <= max ? null : `Enter a number from ${min} to ${max}`),
    ]),
)

export function SettingsForm({settings, server}: { settings: Settings; server: ServerInfo }) {
    const queryClient = useQueryClient()
    const form = useForm<SettingsValues>({
        initialValues: toValues(settings),
        validate: {
            ...numberRules,
            accept_after_max: (v, values) =>
                values.auth_mode === 'random' && v < values.accept_after
                    ? 'Must not be below the earliest attempt'
                    : numberRules.accept_after_max(v),
            commands: {
                command: (v, values) =>
                    v.trim() && values.commands.filter((c) => c.command.trim() === v.trim()).length > 1 ? 'Already listed' : null,
            },
        },
    })
    const dirty = form.isDirty()
    useUnsavedChanges(dirty)

    const load = (next: Settings) => {
        const values = toValues(next)
        form.setValues(values)
        form.resetDirty(values)
    }

    // pick up changes made elsewhere, unless that would overwrite edits
    useEffect(() => {
        if (!form.isDirty()) load(settings)
    }, [settings])

    const save = useMutation({
        mutationFn: (changes: Partial<Settings>) => post<Settings>('/api/settings', changes),
        onSuccess: (saved) => {
            queryClient.setQueryData(settingsQuery.queryKey, saved)
            load(saved)
            void queryClient.invalidateQueries({queryKey: serverQuery.queryKey})
        },
    })

    const regenerate = useMutation({
        mutationFn: () => post<ServerInfo>('/api/server/regenerate-key', {}),
        onSuccess: (info) => queryClient.setQueryData(serverQuery.queryKey, info),
    })

    const confirmRegenerate = () =>
        modals.openConfirmModal({
            title: 'Generate a new host key?',
            children: <Text size="sm">Returning visitors will see that the host key changed. This takes effect
                immediately.</Text>,
            labels: {confirm: 'Generate new key', cancel: 'Cancel'},
            confirmProps: {color: 'red'},
            onConfirm: () => regenerate.mutate(),
        })

    const {auth_mode, pubkey_auth} = form.values

    const text = (key: keyof SettingsValues, label: string, description?: string) => (
        <TextInput label={label} description={description} {...form.getInputProps(key)} />
    )
    const area = (key: keyof SettingsValues, label: string, description?: string) => (
        <Textarea label={label} description={description} autosize minRows={3} maxRows={10}
                  spellCheck={false} {...form.getInputProps(key)} />
    )
    const number = (key: keyof typeof NUMBERS, label: string, description?: string) => (
        <NumberInput
            label={label}
            description={description}
            min={NUMBERS[key][0]}
            max={NUMBERS[key][1]}
            allowDecimal={false}
            allowNegative={false}
            {...form.getInputProps(key)}
        />
    )
    const toggle = (key: keyof SettingsValues, label: string, description?: string) => (
        <Switch label={label} description={description} {...form.getInputProps(key, {type: 'checkbox'})} />
    )
    const select = (key: keyof SettingsValues, label: string, data: [string, string][], description?: string) => (
        <Select
            label={label}
            description={description}
            allowDeselect={false}
            data={data.map(([value, name]) => ({value, label: name}))}
            {...form.getInputProps(key)}
        />
    )
    const algorithms = (key: keyof ServerInfo['supported'], label: string) => (
        <MultiSelect
            label={label}
            placeholder={form.values[key].length ? undefined : 'Library defaults'}
            data={server.supported[key]}
            searchable
            clearable
            {...form.getInputProps(key)}
        />
    )
    const columns = {base: 1, sm: 2}

    return (
        <form id="settings-form" onSubmit={form.onSubmit((values) => save.mutate(changedSettings(values, settings)))}>
            <Fieldset variant="unstyled" disabled={save.isPending}>
                <Stack>
                    <SectionCard title="Server identity">
                        <Stack>
                            <SimpleGrid cols={columns}>
                                {text('hostname', 'Hostname', 'Shown in the shell prompt and uname.')}
                                {text('banner', 'SSH version string', 'What scanners see, after “SSH-2.0-”. Restarts the listener.')}
                                {text('kernel', 'Kernel release', 'Reported by uname -r and uname -a.')}
                            </SimpleGrid>
                            {area('pre_login_banner', 'Pre-login banner', 'Shown before the password prompt. Empty shows none.')}
                            {area('motd', 'Message of the day', 'Shown after an interactive login. Empty shows none.')}
                        </Stack>
                    </SectionCard>

                    <SectionCard title="Authentication">
                        <Stack>
                            {select(
                                'auth_mode',
                                'Login behaviour',
                                Object.entries(AUTH_MODES).map(([value, [name]]) => [value, name]),
                                AUTH_MODES[auth_mode][1],
                            )}
                            <SimpleGrid cols={columns}>
                                {(auth_mode === 'attempt' || auth_mode === 'random') &&
                                    number(
                                        'accept_after',
                                        auth_mode === 'random' ? 'Earliest attempt accepted' : 'Accept on attempt #',
                                        '1 accepts the first password tried.',
                                    )}
                                {auth_mode === 'random' && number('accept_after_max', 'Latest attempt accepted')}
                                {auth_mode === 'list' && area('allowed_users', 'Allowed users', 'One per line. Empty allows any user.')}
                                {auth_mode === 'list' && area('allowed_passwords', 'Allowed passwords', 'One per line. Empty allows any password.')}
                                {auth_mode !== 'none' && area('denied_users', 'Always refuse these users', 'One per line.')}
                                {number('max_auth_tries', 'Attempts before disconnect', 'OpenSSH defaults to 6.')}
                                {number('auth_delay_ms', 'Delay per attempt (ms)', 'Slows brute-force bots. 0 replies immediately.')}
                            </SimpleGrid>
                            {toggle('password_auth', 'Offer password authentication')}
                            {toggle('pubkey_auth', 'Offer public-key authentication', 'Offered keys are recorded by fingerprint.')}
                            {pubkey_auth && toggle('pubkey_accept', 'Accept any offered public key')}
                        </Stack>
                    </SectionCard>

                    <SectionCard title="Listener and host key">
                        <Stack>
                            <Text size="sm">
                                Listening on {server.host}, port {server.ports.join(', ')}
                                {server.listening ? '' : ' (not listening)'}. Ports are set on the command line.
                            </Text>
                            <SimpleGrid cols={columns}>
                                {number('login_timeout', 'Login timeout (seconds)', 'Restarts the listener.')}
                                {select(
                                    'host_key_type',
                                    'Host key type',
                                    [
                                        ['rsa', 'RSA'],
                                        ['ed25519', 'Ed25519'],
                                        ['ecdsa', 'ECDSA (P-256)'],
                                    ],
                                    'Restarts the listener.',
                                )}
                                {algorithms('kex_algs', 'Key exchange')}
                                {algorithms('encryption_algs', 'Ciphers')}
                                {algorithms('mac_algs', 'MACs')}
                            </SimpleGrid>
                            <Text size="xs" ff="monospace" style={{wordBreak: 'break-all'}}>
                                {server.host_key.algorithm} {server.host_key.fingerprint}
                            </Text>
                            <Group>
                                <Button variant="default" size="xs" loading={regenerate.isPending}
                                        onClick={confirmRegenerate}>
                                    Generate a new host key
                                </Button>
                            </Group>
                            {regenerate.isError && <Alert color="red">{regenerate.error.message}</Alert>}
                        </Stack>
                    </SectionCard>

                    <SectionCard title="Shell and sessions">
                        <Stack>
                            {toggle('shell_enabled', 'Allow interactive shell')}
                            {toggle('allow_exec', 'Answer one-off commands (ssh host cmd)', 'Commands are recorded either way.')}
                            <SimpleGrid cols={columns}>
                                {select('unknown_command', 'Unknown commands', [
                                    ['not_found', '“command not found”'],
                                    ['silent', 'Print nothing'],
                                ])}
                                {number('idle_timeout', 'Idle timeout (seconds)')}
                                {number('session_seconds', 'Session time limit (seconds)')}
                                {number('max_commands', 'Commands per session')}
                                {number('max_sessions', 'Max concurrent sessions')}
                                {number('max_sessions_per_ip', 'Max concurrent sessions per IP')}
                                {number('retention_days', 'Keep history for (days)', 'Older sessions are deleted automatically.')}
                            </SimpleGrid>
                        </Stack>
                    </SectionCard>

                    <SectionCard
                        title="Blocked IPs">{area('blocked_ips', 'Blocked IP addresses', 'One per line.')}</SectionCard>

                    <SectionCard title="Fake command responses">
                        <Stack gap="xs">
                            <Text size="xs" c="dimmed">
                                Exact matches override the built-in commands.
                            </Text>
                            {form.values.commands.map((_, i) => (
                                <Group key={i} align="flex-start" wrap="nowrap">
                                    <TextInput aria-label="Command" placeholder="command"
                                               ff="monospace" {...form.getInputProps(`commands.${i}.command`)} />
                                    <Textarea aria-label="Output" placeholder="output" ff="monospace" autosize
                                              flex={1} {...form.getInputProps(`commands.${i}.output`)} />
                                    <ActionIcon variant="subtle" color="red" size="lg" aria-label="Remove command"
                                                onClick={() => form.removeListItem('commands', i)}>
                                        <IconTrash size={18}/>
                                    </ActionIcon>
                                </Group>
                            ))}
                            <Group>
                                <Button variant="default" size="xs"
                                        onClick={() => form.insertListItem('commands', {command: '', output: ''})}>
                                    Add command
                                </Button>
                            </Group>
                            <BuiltinCommands/>
                        </Stack>
                    </SectionCard>
                </Stack>
            </Fieldset>

            {/* keeps the last card clear of the floating bar */}
            <div style={{height: 80}}/>
            <Affix position={{bottom: 16, left: 80, right: 16}} zIndex={100}>
                <Card maw={1216} mx="auto" padding="sm" shadow="md">
                    <Group>
                        {/* Affix is portalled outside the form */}
                        <Button type="submit" form="settings-form" disabled={!dirty} loading={save.isPending}>
                            Save changes
                        </Button>
                        <Button
                            variant="default"
                            disabled={!dirty || save.isPending}
                            onClick={() => {
                                load(settings)
                                form.clearErrors()
                                save.reset()
                            }}
                        >
                            Discard
                        </Button>
                        <Text size="sm" role="status"
                              c={save.isError || Object.keys(form.errors).length ? 'red' : 'dimmed'}>
                            {save.isError
                                ? `Not saved: ${save.error.message}`
                                : Object.keys(form.errors).length
                                    ? 'Not saved: check the highlighted fields.'
                                    : dirty
                                        ? 'Unsaved changes'
                                        : save.isSuccess
                                            ? 'Saved.'
                                            : ''}
                        </Text>
                    </Group>
                </Card>
            </Affix>
        </form>
    )
}
