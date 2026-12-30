import {BarChart} from '@mantine/charts'
import {Box} from '@mantine/core'

import type {Period, Stats} from '../api/types'
import {bucketLabel, num, periodName} from '../lib/format'

export function ConnectionsChart({stats, period}: { stats: Stats; period: Period }) {
    const data = stats.timeline.map((t) => ({time: bucketLabel(period, t.time), Connections: t.connections}))
    return (
        <Box flex={1} role="img"
             aria-label={`${num(stats.summary.connections)} connections in the last ${periodName[period]}`}>
            <BarChart
                h="100%"
                mih={260}
                data={data}
                dataKey="time"
                series={[{name: 'Connections', color: 'teal'}]}
                gridAxis="x"
                tickLine="none"
                valueFormatter={num}
                yAxisProps={{allowDecimals: false}}
                barProps={{radius: [3, 3, 0, 0], minPointSize: 3}}
            />
        </Box>
    )
}
