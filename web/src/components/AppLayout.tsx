import type {ReactNode} from 'react'
import {
    ActionIcon,
    AppShell,
    Box,
    Center,
    Stack,
    Text,
    Tooltip,
    useComputedColorScheme,
    useMantineColorScheme
} from '@mantine/core'
import {
    IconAdjustmentsHorizontal,
    IconChartBar,
    IconChartPie,
    IconKey,
    IconLogout,
    IconMoon,
    IconSun,
    IconTable,
    IconTerminal2,
    IconWorld,
} from '@tabler/icons-react'
import {Link, useRouterState} from '@tanstack/react-router'

import {useLiveUpdates} from '../hooks/useLiveUpdates'
import {confirmLeave} from '../hooks/useUnsavedChanges'

const NAV = [
    {to: '/', label: 'Overview', icon: IconChartBar},
    {to: '/map', label: 'Map', icon: IconWorld},
    {to: '/stats', label: 'Statistics', icon: IconChartPie},
    {to: '/sessions', label: 'Sessions', icon: IconTable},
    {to: '/credentials', label: 'Credentials', icon: IconKey},
    {to: '/commands', label: 'Commands', icon: IconTerminal2},
    {to: '/settings', label: 'Settings', icon: IconAdjustmentsHorizontal},
] as const

const STATUS = {
    connecting: {color: 'gray', label: 'Connecting'},
    live: {color: 'green', label: 'Live'},
    reconnecting: {color: 'red', label: 'Reconnecting'},
}

export function AppLayout({children}: { children: ReactNode }) {
    const pathname = useRouterState({select: (s) => s.location.pathname})
    const status = STATUS[useLiveUpdates()]
    const {setColorScheme} = useMantineColorScheme()
    const dark = useComputedColorScheme('light') === 'dark'
    const themeLabel = dark ? 'Switch to light theme' : 'Switch to dark theme'

    return (
        <AppShell navbar={{width: 64, breakpoint: 0}} padding={{base: 'sm', sm: 'xl'}}>
            <AppShell.Navbar py="sm" bg="var(--sh-surface)" style={{borderColor: 'var(--sh-border)'}} aria-label="Main">
                <Stack align="center" gap="xs" h="100%">
                    <Center w={38} h={38} mb="sm" bg="var(--mantine-primary-color-filled)" style={{borderRadius: 11}}
                            aria-hidden>
                        <Text fw={700} ff="monospace" c="var(--mantine-primary-color-contrast)">
                            sh
                        </Text>
                    </Center>
                    {NAV.map(({to, label, icon: Icon}) => {
                        const active = to === '/' ? pathname === '/' : pathname.startsWith(to)
                        return (
                            <Tooltip key={to} label={label} position="right">
                                <ActionIcon
                                    component={Link}
                                    to={to}
                                    size={42}
                                    variant={active ? 'light' : 'subtle'}
                                    color={active ? 'teal' : 'gray'}
                                    c={active ? undefined : 'dimmed'}
                                    aria-label={label}
                                    aria-current={active ? 'page' : undefined}
                                >
                                    <Icon size={20} stroke={1.8}/>
                                </ActionIcon>
                            </Tooltip>
                        )
                    })}
                    <Box flex={1}/>
                    <Tooltip label={themeLabel} position="right">
                        <ActionIcon size={42} variant="subtle" color="gray" aria-label={themeLabel}
                                    onClick={() => setColorScheme(dark ? 'light' : 'dark')}>
                            {dark ? <IconMoon size={20}/> : <IconSun size={20}/>}
                        </ActionIcon>
                    </Tooltip>
                    <form
                        method="post"
                        action="/logout"
                        onSubmit={(e) => {
                            e.preventDefault()
                            const form = e.currentTarget
                            void confirmLeave().then((ok) => ok && form.submit())
                        }}
                    >
                        <Tooltip label="Log out" position="right">
                            <ActionIcon type="submit" size={42} variant="subtle" color="gray" aria-label="Log out">
                                <IconLogout size={20}/>
                            </ActionIcon>
                        </Tooltip>
                    </form>
                    <Tooltip label={status.label} position="right">
                        <Box p="xs" role="status" aria-label={status.label}>
                            <Box w={10} h={10} bg={`${status.color}.6`} style={{borderRadius: '50%'}}/>
                        </Box>
                    </Tooltip>
                </Stack>
            </AppShell.Navbar>
            <AppShell.Main>
                <Box maw={1216} mx="auto">
                    {children}
                </Box>
            </AppShell.Main>
        </AppShell>
    )
}
