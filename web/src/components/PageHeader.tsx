import type {ReactNode} from 'react'
import {Box, Group, Text, Title} from '@mantine/core'

export function PageHeader({title, description, children}: {
    title: string;
    description: string;
    children?: ReactNode
}) {
    return (
        <Group justify="space-between" align="flex-end" mb="lg">
            <Box>
                <Title order={1} fz={24}>
                    {title}
                </Title>
                <Text c="dimmed">{description}</Text>
            </Box>
            {children}
        </Group>
    )
}
