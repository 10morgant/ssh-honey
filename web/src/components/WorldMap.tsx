import {type KeyboardEvent, type PointerEvent, useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react'
import {ActionIcon, Box, Group, Stack, Text} from '@mantine/core'
import {IconArrowsMaximize, IconMinus, IconPlus} from '@tabler/icons-react'
import {useQuery} from '@tanstack/react-query'

import {worldQuery} from '../api/queries'
import type {Country, Place, World} from '../api/types'
import {num} from '../lib/format'
import {QueryState} from './QueryState'

const LAND = 'color-mix(in srgb, var(--mantine-color-dimmed) 16%, var(--sh-surface))'
const MIN_WIDTH = 6

interface View {
    cx: number
    cy: number
    w: number
}

interface WorldMapProps {
    countries: Country[]
    places: Place[]
    selected?: string
    onSelect: (code: string) => void
    /** Static maps (the overview) only report clicks. */
    interactive?: boolean
}

const limit = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi)

/** Zoomable, pannable choropleth. The country list beside it is the keyboard-accessible equivalent. */
export function WorldMap(props: WorldMapProps) {
    const world = useQuery(worldQuery)
    return <QueryState query={world}>{(data) => <MapCanvas world={data} {...props} />}</QueryState>
}

function MapCanvas({world, countries, places, selected, onSelect, interactive = false}: WorldMapProps & { world: World }) {
    const stage = useRef<HTMLDivElement>(null)
    const svg = useRef<SVGSVGElement>(null)
    const size = useRef({w: 0, h: 0})
    const view = useRef<View>({cx: world.width / 2, cy: world.height / 2, w: world.width})
    const frame = useRef(0)
    const dragged = useRef(false)
    const pointers = useRef(new Map<number, { x: number; y: number }>())
    const pinch = useRef(0)
    const [ready, setReady] = useState(false)
    const [dragging, setDragging] = useState(false)
    const [limits, setLimits] = useState({canZoomIn: true, canZoomOut: false})

    const byCode = useMemo(() => new Map(countries.map((c) => [c.code, c])), [countries])
    const peak = Math.max(1, ...countries.map((c) => c.connections))
    const placePeak = Math.max(1, ...places.map((p) => p.connections))
    // the selected outline is drawn last so its border is not covered
    const shapes = useMemo(
        () => [...world.countries].sort((a, b) => Number(a.code === selected) - Number(b.code === selected)),
        [world, selected],
    )
    const pins = useMemo(() => [...places].sort((a, b) => b.connections - a.connections), [places])

    const fitWidth = () => Math.max(world.width, (world.height * size.current.w) / (size.current.h || 1))

    // Writes the view straight to the DOM so panning does not re-render hundreds of paths.
    const apply = () => {
        const {w: W, h: H} = size.current
        if (!W || !H || !svg.current) return
        const v = view.current
        v.w = limit(v.w, MIN_WIDTH, fitWidth())
        const vh = (v.w * H) / W
        v.cx = v.w >= world.width ? world.width / 2 : limit(v.cx, v.w / 2, world.width - v.w / 2)
        v.cy = vh >= world.height ? world.height / 2 : limit(v.cy, vh / 2, world.height - vh / 2)
        svg.current.setAttribute('viewBox', `${v.cx - v.w / 2} ${v.cy - vh / 2} ${v.w} ${vh}`)
        // keeps pins a constant size on screen
        const unit = W / v.w
        svg.current.querySelectorAll<SVGCircleElement>('circle[data-px]').forEach((el) => {
            el.setAttribute('r', String(Number(el.dataset.px) / unit))
        })
        const canZoomIn = v.w > MIN_WIDTH + 1e-6
        const canZoomOut = v.w < fitWidth() - 1e-6
        setLimits((prev) => (prev.canZoomIn === canZoomIn && prev.canZoomOut === canZoomOut ? prev : {canZoomIn, canZoomOut}))
    }
    // new pins need their radius
    useLayoutEffect(apply)

    const fit = (): View => ({cx: world.width / 2, cy: world.height / 2, w: fitWidth()})

    const flyTo = (target: View) => {
        cancelAnimationFrame(frame.current)
        if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
            view.current = {...target}
            apply()
            return
        }
        const from = {...view.current}
        const t0 = performance.now()
        const step = (now: number) => {
            const k = Math.min(1, (now - t0) / 380)
            const e = 1 - (1 - k) ** 3
            view.current = {
                cx: from.cx + (target.cx - from.cx) * e,
                cy: from.cy + (target.cy - from.cy) * e,
                w: from.w + (target.w - from.w) * e,
            }
            apply()
            if (k < 1) frame.current = requestAnimationFrame(step)
        }
        frame.current = requestAnimationFrame(step)
    }

    // px, py are screen offsets within the stage; the world point under them stays put
    const zoomAt = (factor: number, px = size.current.w / 2, py = size.current.h / 2) => {
        const {w: W, h: H} = size.current
        const v = view.current
        const vh = (v.w * H) / W
        const wx = v.cx - v.w / 2 + (px / W) * v.w
        const wy = v.cy - vh / 2 + (py / H) * vh
        const w = limit(v.w * factor, MIN_WIDTH, fitWidth())
        const nh = (w * H) / W
        view.current = {w, cx: wx - (px / W) * w + w / 2, cy: wy - (py / H) * nh + nh / 2}
        apply()
    }
    const zoomBy = (factor: number) => {
        cancelAnimationFrame(frame.current)
        zoomAt(factor)
    }
    const offset = (e: { clientX: number; clientY: number }) => {
        const r = stage.current!.getBoundingClientRect()
        return [e.clientX - r.left, e.clientY - r.top] as const
    }

    const goTo = () => {
        if (!selected) return flyTo(fit())
        let box = world.countries.find((c) => c.code === selected)?.box
        const own = places.filter((p) => p.code === selected)
        if (!box && own.length) {
            const xs = own.map((p) => p.lon + 180)
            const ys = own.map((p) => world.north - p.lat)
            box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
        }
        if (!box) return
        const {w: W, h: H} = size.current
        flyTo({
            cx: (box[0] + box[2]) / 2,
            cy: (box[1] + box[3]) / 2,
            w: Math.max(24, (box[2] - box[0]) * 1.5, ((box[3] - box[1]) * 1.5 * W) / H),
        })
    }

    useEffect(() => {
        const el = stage.current!
        const observer = new ResizeObserver(() => {
            const wasFit = !size.current.w || view.current.w >= fitWidth() - 1e-6
            size.current = {w: el.clientWidth, h: el.clientHeight}
            if (wasFit) view.current.w = fitWidth()
            apply()
            setReady(size.current.w > 0)
        })
        observer.observe(el)
        if (!interactive) return () => observer.disconnect()
        // must be non-passive to stop the page scrolling while zooming
        const wheel = (e: WheelEvent) => {
            e.preventDefault()
            cancelAnimationFrame(frame.current)
            zoomAt(Math.exp(e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0016)), ...offset(e))
        }
        el.addEventListener('wheel', wheel, {passive: false})
        return () => {
            observer.disconnect()
            el.removeEventListener('wheel', wheel)
            cancelAnimationFrame(frame.current)
        }
    }, [])

    useEffect(() => {
        if (ready) goTo()
    }, [selected, ready])

    const start = useRef({x: 0, y: 0})
    const spread = () => {
        const [a, b] = [...pointers.current.values()]
        return Math.hypot(a.x - b.x, a.y - b.y)
    }
    const onPointerDown = (e: PointerEvent) => {
        if ((e.target as Element).closest('[data-map-controls]')) return
        pointers.current.set(e.pointerId, {x: e.clientX, y: e.clientY})
        if (pointers.current.size === 1) {
            start.current = {x: e.clientX, y: e.clientY}
            dragged.current = false
        }
        if (pointers.current.size === 2) pinch.current = spread()
    }
    const onPointerMove = (e: PointerEvent) => {
        const last = pointers.current.get(e.pointerId)
        if (!last) return
        if (pointers.current.size === 1) {
            if (!dragged.current && Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) < 5) return
            if (!dragged.current) {
                dragged.current = true
                cancelAnimationFrame(frame.current)
                stage.current!.setPointerCapture(e.pointerId)
                setDragging(true)
            }
            const unit = size.current.w / view.current.w
            view.current.cx -= (e.clientX - last.x) / unit
            view.current.cy -= (e.clientY - last.y) / unit
            apply()
        } else if (pointers.current.size === 2) {
            dragged.current = true
            pointers.current.set(e.pointerId, {x: e.clientX, y: e.clientY})
            const now = spread()
            const [a, b] = [...pointers.current.values()]
            const r = stage.current!.getBoundingClientRect()
            if (pinch.current && now) zoomAt(pinch.current / now, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top)
            pinch.current = now
        }
        pointers.current.set(e.pointerId, {x: e.clientX, y: e.clientY})
    }
    const release = (e: PointerEvent) => {
        pointers.current.delete(e.pointerId)
        pinch.current = 0
        if (!pointers.current.size) {
            setDragging(false)
            setTimeout(() => (dragged.current = false), 0)
        }
    }
    const onKeyDown = (e: KeyboardEvent) => {
        if (e.target !== stage.current || e.ctrlKey || e.metaKey || e.altKey) return
        const step = view.current.w * 0.12
        const moves: Record<string, [number, number]> = {
            ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
        }
        if (moves[e.key]) {
            view.current.cx += moves[e.key][0]
            view.current.cy += moves[e.key][1]
            apply()
        } else if (e.key === '+' || e.key === '=') zoomAt(1 / 1.4)
        else if (e.key === '-' || e.key === '_') zoomAt(1.4)
        else if (e.key === '0') flyTo(fit())
        else return
        e.preventDefault()
    }

    const control = (label: string, icon: React.ReactNode, onClick: () => void, disabled = false) => (
        <ActionIcon variant="default" size={40} radius="md" aria-label={label} title={label} onClick={onClick}
                    disabled={disabled} style={{boxShadow: 'var(--mantine-shadow-sm)'}}>
            {icon}
        </ActionIcon>
    )

    return (
        <Box
            ref={stage}
            {...(interactive && {
                tabIndex: 0,
                role: 'group',
                'aria-label': 'Interactive map. Arrow keys pan, plus and minus zoom, 0 resets.',
                onPointerDown,
                onPointerMove,
                onPointerUp: release,
                onPointerCancel: release,
                onDoubleClick: (e: React.MouseEvent) => {
                    if ((e.target as Element).closest('[data-map-controls]')) return
                    cancelAnimationFrame(frame.current)
                    zoomAt(1 / 1.8, ...offset(e))
                },
                onKeyDown,
            })}
            style={{
                position: 'relative',
                overflow: 'hidden',
                width: '100%',
                aspectRatio: interactive ? '2 / 1' : '360 / 142',
                minHeight: interactive ? 440 : undefined,
                borderRadius: 'var(--mantine-radius-md)',
                background: 'var(--sh-sunken)',
                ...(interactive && {cursor: dragging ? 'grabbing' : 'grab', touchAction: 'none', userSelect: 'none'}),
            }}
        >
            <svg ref={svg} width="100%" height="100%" style={{display: 'block'}} role="img"
                 aria-label="World map of connection sources, shaded by number of connections. The country list has the same data.">
                <g>
                    {shapes.map((shape, i) => {
                        const c = byCode.get(shape.code)
                        const share = c ? 16 + (64 * Math.log1p(c.connections)) / Math.log1p(peak) : 0
                        const isSelected = shape.code !== '' && shape.code === selected
                        return (
                            <path
                                key={`${shape.code}-${i}`}
                                d={shape.d}
                                vectorEffect="non-scaling-stroke"
                                strokeLinejoin="round"
                                stroke={isSelected ? 'var(--sh-accent)' : 'var(--sh-surface)'}
                                strokeWidth={isSelected ? 2.2 : 0.7}
                                style={{
                                    fill: c ? `color-mix(in srgb, var(--sh-viz-1) ${share.toFixed(0)}%, ${LAND})` : LAND,
                                    cursor: c ? 'pointer' : undefined,
                                }}
                                onClick={shape.code ? () => !dragged.current && onSelect(shape.code) : undefined}
                            >
                                <title>
                                    {c ? `${c.name}: ${num(c.connections)} connections from ${num(c.ips)} IPs` : `${shape.name}: no connections`}
                                </title>
                            </path>
                        )
                    })}
                </g>
                <g>
                    {pins.map((p) => (
                        <circle
                            key={`${p.lat},${p.lon}`}
                            data-px={interactive ? 3.5 + Math.sqrt(p.connections / placePeak) * 8 : 2 + Math.sqrt(p.connections / placePeak) * 5}
                            cx={p.lon + 180}
                            cy={world.north - p.lat}
                            fill="var(--sh-viz-2)"
                            fillOpacity={0.62}
                            stroke="var(--sh-surface)"
                            vectorEffect="non-scaling-stroke"
                            style={{cursor: 'pointer'}}
                            onClick={() => !dragged.current && onSelect(p.code)}
                        >
                            <title>{`${[p.city, p.country].filter(Boolean).join(', ')}: ${num(p.connections)} connections from ${num(p.ips)} IPs`}</title>
                        </circle>
                    ))}
                </g>
            </svg>
            {interactive && <>
            <Stack gap={6} data-map-controls style={{position: 'absolute', top: 12, right: 12}}>
                {control('Zoom in', <IconPlus size={20}/>, () => zoomBy(1 / 1.6), !limits.canZoomIn)}
                {control('Zoom out', <IconMinus size={20}/>, () => zoomBy(1.6), !limits.canZoomOut)}
                {control('Reset view', <IconArrowsMaximize size={18}/>, () => flyTo(fit()))}
            </Stack>
            <Stack
                gap={5}
                aria-hidden
                p="xs"
                style={{
                    position: 'absolute',
                    bottom: 12,
                    left: 12,
                    border: '1px solid var(--sh-border)',
                    borderRadius: 'var(--mantine-radius-md)',
                    background: 'color-mix(in srgb, var(--sh-surface) 90%, transparent)',
                    pointerEvents: 'none',
                }}
            >
                <Text size="xs" c="dimmed">Connections per country</Text>
                <Box h={8} w={120} style={{
                    borderRadius: 4,
                    background: `linear-gradient(90deg, color-mix(in srgb, var(--sh-viz-1) 16%, ${LAND}), color-mix(in srgb, var(--sh-viz-1) 80%, ${LAND}))`,
                }}/>
                <Group justify="space-between" gap="xs">
                    <Text size="xs" c="dimmed">Fewer</Text>
                    <Text size="xs" c="dimmed">More</Text>
                </Group>
                <Group gap={6}>
                    <Box w={9} h={9} style={{borderRadius: '50%', background: 'var(--sh-viz-2)', opacity: 0.8}}/>
                    <Text size="xs" c="dimmed">City</Text>
                </Group>
            </Stack>
            </>}
        </Box>
    )
}
