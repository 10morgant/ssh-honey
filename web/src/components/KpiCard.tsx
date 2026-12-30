import {Card, Text} from '@mantine/core'
import {Sparkline} from '@mantine/charts'

import type {Period} from '../api/types'
import {num, periodName} from '../lib/format'

interface KpiCardProps {
    label: string
    value: number
    before: number
    comparable: boolean
    period: Period
    primary?: boolean
    trend?: number[]
}

function delta({value, before, comparable, period}: KpiCardProps) {
    const name = periodName[period]
    if (!comparable) return 'Earlier period not retained'
    if (!before) return value ? `New: none in the previous ${name}` : `None in this or the previous ${name}`
    const pct = Math.round(((value - before) / before) * 100)
    return pct ? `${pct > 0 ? '▲' : '▼'} ${Math.abs(pct)}% vs previous ${name}` : `No change vs previous ${name}`
}

export function KpiCard(props: KpiCardProps) {
    const {label, value, primary, trend} = props
    return (
        <Card h="100%">
            <Text size="xs" fw={600} c="dimmed">
                {label}
            </Text>
            <Text fz={primary ? 42 : 30} fw={700} ff="monospace" lh={1.2} c={primary ? 'var(--sh-accent)' : undefined}>
                {num(value)}
            </Text>
            <Text size="xs" c="dimmed">
                {delta(props)}
            </Text>
            {trend && <Sparkline data={trend} h={40} mt="auto" pt="xs" color="teal" curveType="linear" fillOpacity={0}
                                 strokeWidth={1.6} aria-hidden/>}
        </Card>
    )
}
