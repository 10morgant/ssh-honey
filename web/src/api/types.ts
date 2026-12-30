// Shapes returned by main.py and geo.py. All times are Unix seconds.

export const PERIODS = ['24h', '30d', '1y'] as const
export type Period = (typeof PERIODS)[number]

export interface Geo {
    country_code: string
    country: string
    city: string
    region: string
    lat: number | null
    lon: number | null
}

export interface Network {
    asn: number | null
    org: string
    tor: boolean
    cloud: string | null
}

export interface HoneypotEvent {
    id: number
    session: number
    time: number
    ip: string
    kind: string
    username: string | null
    data: string | null
}

export type RecentEvent = HoneypotEvent & { geo: Geo | null; net: Network | null }

export interface Session {
    id: number
    ip: string
    started: number
    ended: number | null
    port: number | null
    client: string | null
    hassh: string | null
    username: string | null
    term: string | null
    logins: number
    commands: number
    active?: boolean
    geo: Geo | null
    net: Network | null
}

export interface Summary {
    connections: number
    sources: number
    logins: number
    commands: number
}

export interface Country {
    code: string
    name: string
    connections: number
    ips: number
}

export interface Place {
    lat: number
    lon: number
    city: string
    country: string
    code: string
    connections: number
    ips: number
}

export interface Ranked {
    name: string
    n: number
}

export interface Stats {
    period: Period
    summary: Summary
    previous: Summary & { comparable: boolean }
    timeline: { time: number; connections: number }[]
    coverage: { start: number; requested_start: number; retention_days: number }
    geo: {
        countries: Country[]
        places: Place[]
        unlocated: number
        database: { available: boolean; built?: string; attribution?: string }
    }
    sessions: Session[]
    recent: RecentEvent[]
}

export interface StatsDetail {
    funnel: { sessions: number; logins: number; commands: number }
    engagement: { average_seconds: number; longest_seconds: number; sources: number; returning: number }
    top: Record<'Source IPs' | 'Usernames' | 'Passwords' | 'Commands' | 'SSH clients' | 'Public keys offered', Ranked[]>
    pairs: Ranked[]
    ports: Ranked[]
}

export interface SessionList {
    total: number
    limit: number
    offset: number
    sessions: Session[]
}

export interface SessionCountry {
    code: string
    name: string
    sessions: number
}

export interface CredentialPair {
    username: string
    password: string
    n: number
    ips: number
    first_seen: number
    last_seen: number
}

export interface CredentialList {
    total: number
    attempts: number
    limit: number
    offset: number
    pairs: CredentialPair[]
}

export interface CommandCount {
    command: string
    n: number
    ips: number
    first_seen: number
    last_seen: number
}

export interface CommandList {
    total: number
    attempts: number
    limit: number
    offset: number
    commands: CommandCount[]
}

export interface BuiltinCommands {
    user: string
    commands: { command: string; output: string }[]
}

export interface ApiToken {
    id: number
    name: string
    created: number
    last_used: number | null
}

export interface RelatedGroup {
    sessions: number
    ips: number
    first_seen: number
    last_seen: number
    recent: Session[]
    clients?: { name: string; n: number }[]
}

export interface Fingerprint {
    hassh: string
    kex: string
    enc: string
    mac: string
    cmp: string
    host_key_algs: string
}

export interface SessionKey {
    key: string
    sessions: number
    ips: number
    first_seen: number
}

export interface SessionDetail {
    session: Session
    events: HoneypotEvent[]
    keys: SessionKey[]
    related: {
        ip: RelatedGroup | null
        hassh: RelatedGroup | null
        client: RelatedGroup | null
        fingerprint?: Fingerprint | null
    }
}

export interface ServerInfo {
    listening: boolean
    ports: number[]
    host: string
    host_key: { type: string; algorithm: string; fingerprint: string }
    active: { sessions: number; ips: number }
    supported: Record<'kex_algs' | 'encryption_algs' | 'mac_algs', string[]>
}

/** Mirrors DEFAULTS in main.py */
export interface Settings {
    hostname: string
    banner: string
    kernel: string
    pre_login_banner: string
    motd: string
    login_timeout: number
    host_key_type: 'rsa' | 'ed25519' | 'ecdsa'
    kex_algs: string[]
    encryption_algs: string[]
    mac_algs: string[]
    auth_mode: 'attempt' | 'random' | 'list' | 'none'
    accept_after: number
    accept_after_max: number
    allowed_users: string[]
    allowed_passwords: string[]
    denied_users: string[]
    password_auth: boolean
    pubkey_auth: boolean
    pubkey_accept: boolean
    max_auth_tries: number
    auth_delay_ms: number
    shell_enabled: boolean
    allow_exec: boolean
    unknown_command: 'not_found' | 'silent'
    idle_timeout: number
    session_seconds: number
    max_commands: number
    max_sessions: number
    max_sessions_per_ip: number
    retention_days: number
    blocked_ips: string[]
    commands: Record<string, string>
}

/** World map outlines served from world.json */
export interface World {
    width: number
    height: number
    north: number
    countries: { code: string; name: string; box?: [number, number, number, number]; d: string }[]
}
