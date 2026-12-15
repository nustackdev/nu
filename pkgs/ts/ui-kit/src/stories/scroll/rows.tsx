// Shared bits for the scroll stories: a row of a few lines and its scroll box.

import { itemKeyProps } from "../../lib/scroll/item";

/** A height per row that differs, fixed for a row. */
export const lines = (i: number) => 1 + ((i * 7) % 5);

/** The scroll box every scroll story uses. */
export const BOX = "h-96 w-96 overflow-y-auto rounded-md border border-border-default bg-bg-base";

/** One row: its number and `lines(i) + extra` lines. */
export function Row({ index, extra = 0 }: { index: number; extra?: number }) {
	return (
		<div className="px-3 py-1.5">
			<div className="rounded-sm border border-border-subtle bg-bg-surface px-3 py-2 text-sm text-text-primary">
				<div className="font-mono text-xs text-text-muted">#{index}</div>
				{Array.from({ length: lines(index) + extra }, (_, j) => (
					// biome-ignore lint/suspicious/noArrayIndexKey: fixed lines of a row.
					<div key={j}>
						Line {j + 1} of row {index}
					</div>
				))}
			</div>
		</div>
	);
}

/** A row in a plain list, marked so an anchor finds it. */
export function KeyedRow({ index, extra }: { index: number; extra?: number }) {
	return (
		<div {...itemKeyProps(index)}>
			<Row index={index} extra={extra} />
		</div>
	);
}
