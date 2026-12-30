import type {ReactNode} from 'react'
import type {CardProps} from '@mantine/core'
import {Card, Group, Title} from '@mantine/core'

export function SectionCard({title, aside, children, ...props}: CardProps & {
    title: string;
    aside?: ReactNode;
    children: ReactNode
}) {
    return (
        <Card {...props}>
            <Group justify="space-between" wrap="nowrap" mb="md">
                <Title order={2} fz="sm">
                    {title}
                </Title>
                {aside}
            </Group>
            {children}
        </Card>
    )
}
