// Icon primitive. One icon on the kit's size and tone ladders, whatever kind.
// Design refs:
//   typography.md    §Body sizes (glyph sizes track the text they sit by; an
//                    emoji is text, sized to fill the box)
//   palette.md       text tiers, status hues, accent soft fill and washes
//   space-radius.md  §radius md for the framed tile
//
// `icon` is a lucide component, or a stored value read by ./icon-value.ts:
// "lucide:<name>", "emoji:<char>", "gricon:<seed>", or a bare lucide name.
// Every kind sits in the same box at every size. A value that reads as no
// icon draws `fallback`, and nothing when there is none, so a bad value never
// breaks a row.
//
// A lucide glyph and a gricon are svg, so a parent that sizes its svg (a
// button, a menu item) sizes them too. An emoji is centred in the box with
// its line box collapsed, in the platform's colour font (`font-emoji`). A
// gricon is drawn at the box's pixel size, so it stays crisp. `tone` recolors
// a lucide glyph only: an emoji and a gricon keep their own colors. "inherit"
// (the default) takes the surrounding text color, so an icon in a sentence or
// a nav row reads as part of it.
//
// `inline` sits the icon on the text baseline at the text's own size (1em),
// for a run inside a paragraph; the size ladder applies otherwise. `framed`
// sets it in a soft tinted square, the leading mark of a feature list or a
// page header, tinted by the tone (neutral for inherit and the text tiers).
//
// Decorative unless `label` is set: the text beside it usually names the
// thing. The ref reaches the drawn element, so a popover can anchor on it.

import { cva, type VariantProps } from "class-variance-authority";
import type { LucideIcon } from "lucide-react";
import type * as React from "react";

import { griconShapes } from "../../lib/gricon";
import { iconFor } from "../../lib/icons";
import { TONES, tone as toneClasses } from "../../lib/recipes";
import { cn } from "../../lib/utils";
import { type IconValue, parseIcon } from "./icon-value";

const iconVariants = cva("shrink-0", {
	variants: {
		size: {
			xs: "size-3", // 12
			sm: "size-3.5", // 14
			md: "size-4", // 16
			lg: "size-5", // 20
			xl: "size-6", // 24
			"2xl": "size-8", // 32
			"3xl": "size-12", // 48
		},
		// The kit's tone ladder (lib/recipes.ts), plus `inherit`: no ink of
		// its own, the surrounding text's color.
		tone: { inherit: "", ...toneClasses },
	},
	defaultVariants: {
		size: "md",
		tone: "inherit",
	},
});

/** Icon sizes and tones by key, for a node checking a prop off the wire. */
export const ICON_SIZES = ["xs", "sm", "md", "lg", "xl", "2xl", "3xl"] as const;
export const ICON_TONES = ["inherit", ...TONES] as const;

// The framed square: the glyph plus 8px a side at md, so a framed md icon
// is a 32px tile, one control row high; lg is the 44 row.
const iconFrameVariants = cva("inline-flex shrink-0 items-center justify-center rounded-md", {
	variants: {
		size: {
			xs: "p-1",
			sm: "p-1.5",
			md: "p-2",
			lg: "p-3",
			xl: "p-3",
			"2xl": "p-3",
			"3xl": "p-4",
		},
		tone: {
			inherit: "bg-bg-sunken",
			primary: "bg-bg-sunken",
			secondary: "bg-bg-sunken",
			muted: "bg-bg-sunken",
			accent: "bg-accent-soft",
			ok: "bg-status-ok-wash",
			warn: "bg-status-warn-wash",
			danger: "bg-status-danger-wash",
			info: "bg-status-info-wash",
		},
	},
	defaultVariants: {
		size: "md",
		tone: "inherit",
	},
});

export type IconSize = NonNullable<VariantProps<typeof iconVariants>["size"]>;
export type IconTone = NonNullable<VariantProps<typeof iconVariants>["tone"]>;

/** The box in pixels, what a gricon is drawn at. */
const PX: Record<IconSize, number> = {
	xs: 12,
	sm: 14,
	md: 16,
	lg: 20,
	xl: 24,
	"2xl": 32,
	"3xl": 48,
};

// An emoji's text size per box: a touch under the box at 16 and below (an
// emoji glyph runs wider than its font size), the box itself above.
const EMOJI_TEXT: Record<IconSize, string> = {
	xs: "text-xs",
	sm: "text-sm",
	md: "text-lg",
	lg: "text-2xl",
	xl: "text-[1.5rem]",
	"2xl": "text-display",
	"3xl": "text-[3rem]",
};

/** What `icon` takes: a lucide component, or a stored value (./icon-value.ts). */
export type IconSource = LucideIcon | string;

type Shown = IconValue | { kind: "component"; Glyph: LucideIcon };

function read(icon: IconSource | null | undefined): Shown | null {
	if (icon == null) return null;
	if (typeof icon !== "string") return { kind: "component", Glyph: icon };
	return parseIcon(icon);
}

/** Whether `icon` draws: a component, or a value that reads (a bare emoji does not). */
export function hasIcon(icon: IconSource | null | undefined): boolean {
	return read(icon) !== null;
}

/** A node's `icon` off the wire: the value when it reads, else undefined, warned once. */
export function wireIcon(value: string): string | undefined {
	if (hasIcon(value)) return value;
	// The warning is iconFor's, once per name, so a typo shows in the console.
	if (value !== "") iconFor(value);
	return undefined;
}

export interface IconProps
	extends Omit<React.SVGAttributes<SVGSVGElement>, "children">,
		VariantProps<typeof iconVariants> {
	/** A lucide component or a stored value. Unset or unread draws `fallback`. */
	icon: IconSource | null | undefined;
	/** What draws when `icon` reads as none. */
	fallback?: IconSource;
	/** Text size, on the baseline: a run in a sentence. Ignores `size`. */
	inline?: boolean;
	/** Set in a soft tinted square. */
	framed?: boolean;
	/** What a screen reader calls it. Unset, the icon is decorative. */
	label?: string;
	ref?: React.Ref<HTMLElement & SVGSVGElement>;
}

export function Icon({
	icon,
	fallback,
	size,
	tone,
	inline = false,
	framed = false,
	label,
	className,
	ref,
	...props
}: IconProps) {
	const shown = read(icon) ?? read(fallback);
	if (!shown) return null;
	const box: IconSize = size ?? "md";
	const a11y = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
	const classes = cn(
		iconVariants({ size, tone }),
		inline && "inline size-[1em] align-[-0.125em]",
		framed && tone === "inherit" && "text-text-secondary",
		!framed && className,
	);
	// The icon's own slot and kind after the caller's props: a Slot parent
	// (a popover anchor) passes its handlers through but not its name.
	const own = { ref, "data-slot": "icon", ...a11y };
	let glyph: React.ReactElement | null;
	if (shown.kind === "emoji") {
		glyph = (
			<span
				{...(props as React.HTMLAttributes<HTMLSpanElement>)}
				{...own}
				data-kind="emoji"
				className={cn(
					classes,
					"inline-flex select-none items-center justify-center overflow-visible font-emoji",
					inline ? "text-[1em]" : EMOJI_TEXT[box],
					// After the size: the merge drops a leading that comes before a text size.
					"leading-none",
				)}
			>
				{shown.char}
			</span>
		);
	} else if (shown.kind === "gricon") {
		const px = inline ? 16 : PX[box];
		glyph = (
			<svg
				{...props}
				{...own}
				data-kind="gricon"
				xmlns="http://www.w3.org/2000/svg"
				viewBox={`0 0 ${px} ${px}`}
				className={classes}
				// Shapes jdenticon draws from a hash of the seed: paths and colors
				// only, never the seed's own text.
				// biome-ignore lint/security/noDangerouslySetInnerHtml: generated svg, no user text in it
				dangerouslySetInnerHTML={{ __html: griconShapes(shown.seed, px) }}
			/>
		);
	} else {
		const Glyph = shown.kind === "component" ? shown.Glyph : iconFor(shown.name);
		glyph = Glyph ? <Glyph {...props} {...own} data-kind="lucide" className={classes} /> : null;
	}
	if (!framed || !glyph) return glyph;
	return (
		<span data-slot="icon-frame" className={cn(iconFrameVariants({ size, tone }), className)}>
			{glyph}
		</span>
	);
}

export { iconFrameVariants, iconVariants };
