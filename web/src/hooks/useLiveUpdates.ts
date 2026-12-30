import {useEffect, useState} from 'react'
import {useQueryClient} from '@tanstack/react-query'

import {redirectToLogin} from '../api/client'

export type LiveStatus = 'connecting' | 'live' | 'reconnecting'

/** Refetches stats and sessions when the honeypot pushes events, at most once a second. */
export function useLiveUpdates(): LiveStatus {
    const queryClient = useQueryClient()
    const [status, setStatus] = useState<LiveStatus>('connecting')

    useEffect(() => {
        let socket: WebSocket
        let refresh: number | undefined
        let retry: number | undefined
        let stopped = false

        const connect = () => {
            socket = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/api/live`)
            socket.onopen = () => setStatus('live')
            socket.onmessage = () => {
                refresh ??= window.setTimeout(() => {
                    refresh = undefined
                    void queryClient.invalidateQueries({queryKey: ['stats']})
                    void queryClient.invalidateQueries({queryKey: ['sessions']})
                    void queryClient.invalidateQueries({queryKey: ['credentials']})
                    void queryClient.invalidateQueries({queryKey: ['commands']})
                }, 1000)
            }
            socket.onclose = () => {
                if (stopped) return
                setStatus('reconnecting')
                // an expired login closes the socket silently
                fetch('/api/server', {method: 'HEAD'})
                    .then((r) => r.status === 401 && redirectToLogin())
                    .catch(() => {
                    })
                retry = window.setTimeout(connect, 3000)
            }
        }
        connect()

        return () => {
            stopped = true
            clearTimeout(refresh)
            clearTimeout(retry)
            socket.close()
        }
    }, [queryClient])

    return status
}
