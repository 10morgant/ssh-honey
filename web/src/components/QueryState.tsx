import type {ReactNode} from 'react'
import {Alert, Center, Loader} from '@mantine/core'
import type {UseQueryResult} from '@tanstack/react-query'

export function QueryState<T>({query, children}: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
    // Keep showing cached data if a background refetch fails
    if (query.data !== undefined) return children(query.data)
    if (query.isError) {
        return (
            <Alert color="red" title="Could not load data">
                {query.error.message}
            </Alert>
        )
    }
    return (
        <Center py="xl">
            <Loader aria-label="Loading"/>
        </Center>
    )
}
