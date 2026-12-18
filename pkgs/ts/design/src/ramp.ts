// A data ramp from its samples, for products: no generator, no gamut memo. Between samples it interpolates in
// OKLab, the space the generator draws the ramps in; on a sample it returns the generator's hex verbatim.

const dec = (c: number): number => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const enc = (c: number): number => {
	const x = Math.min(1, Math.max(0, c));
	return x <= 0.0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055;
};

function toLab(hex: string): [number, number, number] {
	const [r, g, b] = [1, 3, 5].map((i) => dec(Number.parseInt(hex.slice(i, i + 2), 16) / 255)) as [
		number,
		number,
		number,
	];
	const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
	const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
	const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
	return [
		0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
		1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
		0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
	];
}

function toHex([L, a, b]: readonly number[]): string {
	const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
	const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
	const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
	const lin = [
		4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
		-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
		-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
	];
	return `#${lin
		.map((c) =>
			Math.round(enc(c) * 255)
				.toString(16)
				.padStart(2, "0"),
		)
		.join("")}`;
}

/** t in [0, 1] (clamped) to hex, from samples at t = k / (samples.length - 1). */
export function sampledRamp(samples: readonly string[]): (t: number) => string {
	const n = samples.length - 1;
	const labs = samples.map(toLab);
	return (t) => {
		const x = Math.min(1, Math.max(0, t)) * n;
		const k = Math.round(x);
		// t = i / 10 lands here as 20.000000000000004 and the like; it is the sample.
		if (Math.abs(x - k) < 1e-9) return samples[k] as string;
		const i = Math.min(n - 1, Math.floor(x));
		const u = x - i;
		const p = labs[i] as number[];
		const q = labs[i + 1] as number[];
		return toHex(p.map((v, j) => v + ((q[j] as number) - v) * u));
	};
}
