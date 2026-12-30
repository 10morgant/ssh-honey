import {QueryClient} from '@tanstack/react-query'

export function getContext() {
    // live updates invalidate stale data, so avoid refetching on every navigation
    const queryClient = new QueryClient({defaultOptions: {queries: {staleTime: 10_000, retry: 1}}})

    return {
        queryClient,
    }
}

export default function TanstackQueryProvider() {
}
