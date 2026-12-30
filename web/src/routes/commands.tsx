import {useEffect} from 'react'
import {Stack} from '@mantine/core'
import {createFileRoute} from '@tanstack/react-router'

import {CommandsTable} from '../components/CommandsTable'
import {PageHeader} from '../components/PageHeader'

export const Route = createFileRoute('/commands')({
    component: CommandsPage,
})

function CommandsPage() {
    useEffect(() => {
        document.title = 'Commands · SSH Honey'
    }, [])

    return (
        <Stack>
            <PageHeader title="Commands" description="What visitors tried to run."/>
            <CommandsTable/>
        </Stack>
    )
}
