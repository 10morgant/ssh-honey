import {CodeHighlightAdapterProvider} from '@mantine/code-highlight'
import {MantineProvider} from '@mantine/core'
import {ModalsProvider} from '@mantine/modals'
import {TanStackDevtools} from '@tanstack/react-devtools'
import type {QueryClient} from '@tanstack/react-query'
import {createRootRouteWithContext, Outlet} from '@tanstack/react-router'
import {TanStackRouterDevtoolsPanel} from '@tanstack/react-router-devtools'

import {AppLayout} from '../components/AppLayout'
import queryDevtools from '../integrations/tanstack-query/devtools'
import {highlightAdapter} from '../lib/highlighter'
import {colorSchemeManager, cssVariablesResolver, theme} from '../theme'

import '@mantine/core/styles.css'
import '@mantine/charts/styles.css'
import '@mantine/code-highlight/styles.css'
import '../styles.css'

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
    component: RootComponent,
})

function RootComponent() {
    return (
        <MantineProvider
            theme={theme}
            cssVariablesResolver={cssVariablesResolver}
            colorSchemeManager={colorSchemeManager}
            defaultColorScheme="auto"
        >
            <CodeHighlightAdapterProvider adapter={highlightAdapter}>
                <ModalsProvider>
                    <AppLayout>
                        <Outlet/>
                    </AppLayout>
                </ModalsProvider>
            </CodeHighlightAdapterProvider>
            <TanStackDevtools
                config={{position: 'bottom-right'}}
                plugins={[{name: 'TanStack Router', render: <TanStackRouterDevtoolsPanel/>}, queryDevtools]}
            />
        </MantineProvider>
    )
}
