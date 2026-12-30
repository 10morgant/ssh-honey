import type {CSSVariablesResolver} from '@mantine/core'
import {Card, createTheme, localStorageColorSchemeManager} from '@mantine/core'

// Values come from ../../palette.css (see PALETTE.md)
export const theme = createTheme({
    primaryColor: 'teal',
    primaryShade: {light: 7, dark: 4},
    autoContrast: true,
    luminanceThreshold: 0.3,
    defaultRadius: 'md',
    colors: {
        teal: ['#effcfa', '#cdf7f1', '#9aeee3', '#62dfd1', '#2fc7b9', '#14aa9e', '#0d8a82', '#0b6e69', '#0f5755', '#114745'],
        gray: ['#f6f8f9', '#eceff1', '#dde2e6', '#c4ccd2', '#97a3ac', '#66737d', '#4f5c66', '#3b4650', '#29333b', '#171d23'],
        dark: ['#eceff1', '#c4ccd2', '#97a3ac', '#66737d', '#29333b', '#20282f', '#171d23', '#0d1216', '#0a0e11', '#06090b'],
    },
    components: {
        Card: Card.extend({
            defaultProps: {withBorder: true, padding: 'lg', radius: 'lg'},
            styles: {root: {backgroundColor: 'var(--sh-surface)', borderColor: 'var(--sh-border)'}},
        }),
    },
})

export const cssVariablesResolver: CSSVariablesResolver = () => ({
    variables: {},
    light: {
        '--mantine-color-body': '#f6f8f9',
        '--mantine-color-text': '#171d23',
        '--mantine-color-dimmed': '#4f5c66',
        '--sh-surface': '#ffffff',
        '--sh-border': '#dde2e6',
        '--sh-sunken': '#eceff1',
        '--sh-viz-1': '#0b7f78',
        '--sh-viz-2': '#c4560a',
        '--sh-accent': '#0b6e69',
    },
    dark: {
        '--mantine-color-body': '#0d1216',
        '--mantine-color-text': '#eceff1',
        '--mantine-color-dimmed': '#97a3ac',
        '--mantine-color-default-border': '#66737d',
        '--sh-surface': '#171d23',
        '--sh-border': '#29333b',
        '--sh-sunken': '#0a0e11',
        '--sh-viz-1': '#2fc7b9',
        '--sh-viz-2': '#f29a5c',
        '--sh-accent': '#62dfd1',
    },
})

// Shares the storage key with the server-rendered login page
export const colorSchemeManager = localStorageColorSchemeManager({key: 'theme'})
