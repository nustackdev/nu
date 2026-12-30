// What a stream and a `merge` need to know about an option: its series, which
// one a key names, and which ones a patch gives new data to.

import type { ChartOption } from "@softstone/ui/chart";

type Item = Record<string, unknown>;

export function isPlain(v: unknown): v is Item {
	return typeof v === "object" && v !== null && !Array.isArray(v);
}

// Where each patch item lands in `list`, ECharts' three passes: same id, then
// same name, then the first slot nothing has claimed yet. An item with an id
// that matches nothing, or one with no free slot left, goes on the end
// (-1). Lands are distinct.
function placements(list: unknown[], patch: Item[]): number[] {
	const at = patch.map(() => -1);
	const taken = new Set<number>();
	const claim = (k: number, i: number) => {
		at[k] = i;
		taken.add(i);
	};
	patch.forEach((item, k) => {
		if (item.id == null) return;
		const i = list.findIndex((e, n) => !taken.has(n) && isPlain(e) && e.id === item.id);
		if (i >= 0) claim(k, i);
	});
	patch.forEach((item, k) => {
		if (at[k] >= 0 || item.id != null || item.name == null) return;
		const i = list.findIndex((e, n) => !taken.has(n) && isPlain(e) && e.name === item.name);
		if (i >= 0) claim(k, i);
	});
	patch.forEach((item, k) => {
		if (at[k] >= 0 || item.id != null) return;
		const i = list.findIndex((_, n) => !taken.has(n));
		if (i >= 0) claim(k, i);
	});
	return at;
}

/** The option's series as a list, however it was spelled. */
export function seriesOf(option: ChartOption): Item[] {
	const s = option.series;
	if (Array.isArray(s)) return s.filter(isPlain);
	return isPlain(s) ? [s] : [];
}

/** Index of the series a key names: a position, an id, or a name. -1 when none. */
export function findSeries(option: ChartOption, key: unknown): number {
	const list = seriesOf(option);
	if (typeof key === "number")
		return Number.isInteger(key) && key >= 0 && key < list.length ? key : -1;
	if (typeof key !== "string") return -1;
	const byId = list.findIndex((s) => s.id === key);
	return byId >= 0 ? byId : list.findIndex((s) => s.name === key);
}

/** Which series a merge patch hands new `data` to, as indexes into the merged option. */
export function seriesWithData(base: ChartOption, patch: ChartOption): number[] {
	const raw = patch.series;
	const items = Array.isArray(raw) ? raw.filter(isPlain) : isPlain(raw) ? [raw] : [];
	const list = seriesOf(base);
	let next = list.length;
	const out: number[] = [];
	placements(list, items).forEach((at, k) => {
		const index = at >= 0 ? at : next++;
		if ("data" in items[k]) out.push(index);
	});
	return out;
}

/** The option with some series' `data` swapped for what a stream holds. */
export function withSeriesData(option: ChartOption, data: Map<number, unknown[]>): ChartOption {
	if (data.size === 0) return option;
	const list = seriesOf(option).map((s, i) => (data.has(i) ? { ...s, data: data.get(i) } : s));
	return { ...option, series: list };
}
