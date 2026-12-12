// The option shape every choice control shares (CheckboxGroup, MultiSelect,
// Autocomplete), and the toggle that keeps a multi pick in option order.

export type ChoiceOption = { value: string; label: string };

/**
 * `list` with `item` ticked on or off, in the order `options` gives. Values
 * the options do not name stay, after the known ones, so a value that lands
 * before its options is not lost.
 */
export function toggleOption(
	list: readonly string[],
	item: string,
	on: boolean,
	options: readonly ChoiceOption[],
): string[] {
	const picked = new Set(list);
	if (on) picked.add(item);
	else picked.delete(item);
	const known = new Set(options.map((o) => o.value));
	return [
		...options.filter((o) => picked.has(o.value)).map((o) => o.value),
		...list.filter((v) => !known.has(v) && picked.has(v)),
	];
}
