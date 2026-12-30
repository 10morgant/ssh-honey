import type {Settings} from '../api/types'

const LIST_KEYS = ['allowed_users', 'allowed_passwords', 'denied_users', 'blocked_ips'] as const
type ListKey = (typeof LIST_KEYS)[number]

/** Lists are edited one item per line, and commands as rows. */
export type SettingsValues = Omit<Settings, ListKey | 'commands'> &
    Record<ListKey, string> & { commands: { command: string; output: string }[] }

export function toValues(settings: Settings): SettingsValues {
    const lists = Object.fromEntries(LIST_KEYS.map((k) => [k, settings[k].join('\n')])) as Record<ListKey, string>
    const commands = Object.entries(settings.commands).map(([command, output]) => ({command, output}))
    return {...settings, ...lists, commands}
}

export function toSettings(values: SettingsValues): Settings {
    const lines = (text: string) => [...new Set(text.split('\n').map((l) => l.trim()).filter(Boolean))]
    const lists = Object.fromEntries(LIST_KEYS.map((k) => [k, lines(values[k])])) as Record<ListKey, string[]>
    return {
        ...values,
        ...lists,
        hostname: values.hostname.trim(),
        banner: values.banner.trim(),
        kernel: values.kernel.trim(),
        commands: Object.fromEntries(
            values.commands.filter((c) => c.command.trim()).map((c) => [c.command.trim(), c.output]),
        ),
    }
}

/** Only what differs, so saving doesn't overwrite settings changed elsewhere. */
export function changedSettings(values: SettingsValues, saved: Settings): Partial<Settings> {
    return Object.fromEntries(
        Object.entries(toSettings(values)).filter(
            ([key, value]) => JSON.stringify(value) !== JSON.stringify(saved[key as keyof Settings]),
        ),
    )
}
