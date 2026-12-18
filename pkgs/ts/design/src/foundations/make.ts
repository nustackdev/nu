// Small builders shared by the foundation sources, so every token carries its status and source the same way.

import type { DtcgDimension, DtcgDuration, Token, TokenStatus, TokenType } from "../types.ts";

/** The html root the docs measure px against; rem values are px / ROOT_PX. */
export const ROOT_PX = 16;

export function px(value: number): DtcgDimension {
	return { value, unit: "px" };
}

/** A px value from the docs as rem, so browser zoom and user font settings scale it. */
export function rem(pxValue: number): DtcgDimension {
	return { value: round(pxValue / ROOT_PX), unit: "rem" };
}

export function ms(value: number): DtcgDuration {
	return { value, unit: "ms" };
}

/** Rounds away float noise (0.1 + 0.2) without hiding real precision. */
export function round(n: number, digits = 6): number {
	const f = 10 ** digits;
	return Math.round(n * f) / f;
}

interface TokenOptions {
	type?: TokenType;
	description?: string;
}

function make<V>(
	status: TokenStatus,
	value: V | string,
	source: string,
	opts: TokenOptions = {},
): Token<V> {
	const t: Token<V> = { $value: value };
	if (opts.type) t.$type = opts.type;
	if (opts.description) t.$description = opts.description;
	t.$extensions = { "dev.nustack": { status, source } };
	return t;
}

/** A value the doc fixes. */
export function locked<V>(value: V | string, source: string, opts?: TokenOptions): Token<V> {
	return make("locked", value, source, opts);
}

/** A value the doc asks for without a number; the description must say how it was derived. */
export function proposed<V>(
	value: V | string,
	source: string,
	description: string,
	opts: Omit<TokenOptions, "description"> = {},
): Token<V> {
	return make("proposed", value, source, { ...opts, description });
}

/** A DTCG alias to another token path. */
export function ref(path: string): string {
	return `{${path}}`;
}
