import {Group, Select, Text} from '@mantine/core'

export const pageSizes = (defaultSize: number) => [10, defaultSize, 50, 75, 100]

export function PageSizeSelect({value, defaultSize, onChange}: {
    value: number
    defaultSize: number
    onChange: (size: number) => void
}) {
    return (
        <Group gap={6}>
            <Text size="xs" c="dimmed">Rows per page</Text>
            <Select aria-label="Rows per page" size="xs" w={72} allowDeselect={false}
                    data={pageSizes(defaultSize).map(String)} value={String(value)}
                    onChange={(v) => v && onChange(Number(v))}/>
        </Group>
    )
}
