import type {ReactNode} from 'react'
import {Box, Group, Progress, Stack, Text} from '@mantine/core'

import {num} from '../lib/format'

export interface RankItem {
    key: string
    label: ReactNode
    value: number
}

export function RankList({items, empty = 'None seen in this period.'}: { items: RankItem[]; empty?: string }) {
    if (!items.length) return <Text c="dimmed">{empty}</Text>
    const top = items[0].value || 1
    return (
        <Stack gap="sm">
            {items.map((item) => (
                <Box key={item.key}>
                    <Group justify="space-between" wrap="nowrap" mb={4}>
                        <Text size="xs" ff="monospace" truncate component="div">
                            {item.label}
                        </Text>
                        <Text size="xs" ff="monospace" c="dimmed">
                            {num(item.value)}
                        </Text>
                    </Group>
                    <Progress size={4} value={Math.max(2, (item.value / top) * 100)} aria-hidden/>
                </Box>
            ))}
        </Stack>
    )
}
