import {useEffect, useRef} from 'react'
import {Text} from '@mantine/core'
import {modals} from '@mantine/modals'
import {useBlocker} from '@tanstack/react-router'

let unsaved = false
let leaving = false

function confirmDiscard() {
    return new Promise<boolean>((resolve) => {
        modals.openConfirmModal({
            title: 'Unsaved changes',
            children: <Text size="sm">You have changes that haven't been saved. Leave the page and discard them?</Text>,
            labels: {confirm: 'Discard and leave', cancel: 'Stay on page'},
            confirmProps: {color: 'red'},
            onConfirm: () => resolve(true),
            // also runs after confirming, when the promise is already settled
            onClose: () => resolve(false),
        })
    })
}

/** For leaving by a full page load (logout), which the router can't intercept. */
export async function confirmLeave() {
    if (!unsaved) return true
    leaving = await confirmDiscard()
    return leaving
}

export function useUnsavedChanges(dirty: boolean) {
    const ref = useRef(dirty)
    ref.current = dirty

    useEffect(() => {
        unsaved = dirty
        return () => {
            unsaved = false
        }
    }, [dirty])

    useBlocker({
        shouldBlockFn: async ({current, next}) =>
            ref.current && current.pathname !== next.pathname && !(await confirmDiscard()),
        // closing or reloading the tab can only show the browser's own prompt
        enableBeforeUnload: () => ref.current && !leaving,
    })
}
