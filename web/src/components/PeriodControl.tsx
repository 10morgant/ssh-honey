import {SegmentedControl} from '@mantine/core'

import type {Period} from '../api/types'

export function PeriodControl({value, onChange}: { value: Period; onChange: (period: Period) => void }) {
    return (
        <SegmentedControl
            aria-label="Time range"
            color="teal"
            bg="transparent"
            bd="1px solid var(--sh-border)"
            withItemsBorders={false}
            value={value}
            onChange={(v) => onChange(v as Period)}
            data={[
                {value: '24h', label: '24 hours'},
                {value: '30d', label: '30 days'},
                {value: '1y', label: '1 year'},
            ]}
        />
    )
}
