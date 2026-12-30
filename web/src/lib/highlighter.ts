import {createShikiAdapter} from '@mantine/code-highlight'

// Only the bash grammar, loaded on demand, to keep shiki out of the main bundle.
async function loadShiki() {
    const [{createHighlighterCore}, {createJavaScriptRegexEngine}] = await Promise.all([
        import('shiki/core'),
        import('shiki/engine/javascript'),
    ])
    return createHighlighterCore({
        langs: [import('shiki/langs/bash.mjs')],
        themes: [],
        engine: createJavaScriptRegexEngine(),
    })
}

export const highlightAdapter = createShikiAdapter(loadShiki)
