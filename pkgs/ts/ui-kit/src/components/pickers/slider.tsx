// Slider: one thumb, or two in range mode, with an optional readout and
// marks under the track.
//
// `range` draws a low and a high thumb (`[min, max]` unless a value says
// otherwise) that cannot cross. The root is then a `role="group"`: name it
// with `aria-labelledby` (or `aria-label`), and each thumb carries its own
// name from `thumbLabels` ("Minimum", "Maximum" by default), so a screen
// reader hears the group, then which end it is on. Keys are a11y.md §3
// Slider. A range shows its "low - high" readout unless `showValue` is off.
//
// Marks sit where the thumb centre sits at that value: Radix keeps a thumb
// inside the track at the ends, so a mark is nudged in by the same amount.

import { cva, type VariantProps } from "class-variance-authority";
import { Slider as SliderPrimitive } from "radix-ui";
import * as React from "react";

import { control } from "../../lib/recipes";
import { cn } from "../../lib/utils";

const sliderVariants = cva(
	[
		"relative flex touch-none select-none items-center",
		"disabled:opacity-50 disabled:pointer-events-none",
	].join(" "),
	{
		variants: {
			size: {
				sm: "",
				md: "",
				lg: "",
			},
			// Plain classes, not data-orientation variants, so a caller's `h-20` on a
			// vertical slider (or `w-40` on a horizontal one) wins the merge.
			orientation: {
				horizontal: "w-full h-5",
				vertical: "h-full w-5 flex-col",
			},
		},
		defaultVariants: {
			size: "md",
			orientation: "horizontal",
		},
	},
);

const sliderTrackSizes = {
	sm: "data-[orientation=horizontal]:h-[3px] data-[orientation=vertical]:w-[3px]",
	md: "data-[orientation=horizontal]:h-1 data-[orientation=vertical]:w-1",
	lg: "data-[orientation=horizontal]:h-[5px] data-[orientation=vertical]:w-[5px]",
} as const;

const sliderThumbSizes = {
	sm: "size-3",
	md: "size-3.5",
	lg: "size-[18px]",
} as const;

export type SliderRange = [number, number];
export type SliderMark = { value: number; label?: string };

// The thumb widths in px, `sliderThumbSizes` above.
const THUMB_PX = { sm: 12, md: 14, lg: 18 } as const;

/** Decimal places in `step`, so 0.1 steps read 0.3 and not 0.30000000000000004. */
export function stepDecimals(step: number): number {
	const s = String(step);
	const e = /e-(\d+)$/.exec(s);
	if (e) return Number(e[1]);
	const dot = s.indexOf(".");
	return dot < 0 ? 0 : s.length - dot - 1;
}

export interface SliderProps
	extends Omit<React.ComponentProps<typeof SliderPrimitive.Root>, "size" | "orientation">,
		Omit<VariantProps<typeof sliderVariants>, "orientation"> {
	/** Two thumbs, a low and a high, in a named group. */
	range?: boolean;
	/** Labelled points under the track. */
	marks?: SliderMark[];
	/** How a value reads in the readout and on a mark without a label. */
	formatValue?: (value: number) => string;
	/** Draw the value (a range's "low - high") at the end of the row. On by default for a range. */
	showValue?: boolean;
	/** Horizontal fills its row's width, vertical its parent's height; a size class in `className` wins. */
	orientation?: "horizontal" | "vertical";
	/** Props for every thumb, the element with `role="slider"`: where aria and an id go. */
	thumbProps?: React.ComponentProps<typeof SliderPrimitive.Thumb>;
	/** One accessible name per thumb, in order (a range's low and high). */
	thumbLabels?: string[];
}

export function Slider({
	range = false,
	marks,
	formatValue,
	showValue = range,
	className,
	style,
	id,
	"aria-label": ariaLabel,
	"aria-labelledby": ariaLabelledBy,
	"aria-describedby": ariaDescribedBy,
	defaultValue,
	value,
	onValueChange,
	min = 0,
	max = 100,
	step = 1,
	thumbLabels = range ? ["Minimum", "Maximum"] : undefined,
	disabled,
	size = "md",
	...props
}: SliderProps) {
	const [own, setOwn] = React.useState<number[]>(defaultValue ?? (range ? [min, max] : [min]));
	const decorated = range || showValue || (marks?.length ?? 0) > 0;
	if (!decorated) {
		return (
			<SliderTrack
				{...props}
				className={className}
				style={style}
				id={id}
				aria-label={ariaLabel}
				aria-labelledby={ariaLabelledBy}
				aria-describedby={ariaDescribedBy}
				value={value}
				defaultValue={defaultValue}
				onValueChange={onValueChange}
				min={min}
				max={max}
				step={step}
				size={size}
				disabled={disabled}
				thumbLabels={thumbLabels}
			/>
		);
	}
	const shown = value ?? own;
	const fmt = formatValue ?? ((n: number) => n.toFixed(stepDecimals(step)));
	const span = max - min || 1;
	const thumb = THUMB_PX[size ?? "md"];
	// A range names its group; a single thumb keeps its name on the root.
	const named = {
		id,
		"aria-label": ariaLabel,
		"aria-labelledby": ariaLabelledBy,
		"aria-describedby": ariaDescribedBy,
	};
	return (
		// biome-ignore lint/a11y/useSemanticElements: a group named by a label elsewhere, not a form section with a legend.
		<div
			role={range ? "group" : undefined}
			data-slot="slider-field"
			data-range={range || undefined}
			data-disabled={disabled || undefined}
			className={cn("flex w-full flex-col gap-1", className)}
			style={style}
			{...(range ? named : {})}
		>
			<div className="flex items-center gap-3">
				<div className="relative flex-1">
					<SliderTrack
						{...props}
						{...(range ? {} : named)}
						value={shown}
						min={min}
						max={max}
						step={step}
						size={size}
						disabled={disabled}
						minStepsBetweenThumbs={range ? 0 : props.minStepsBetweenThumbs}
						thumbLabels={thumbLabels}
						onValueChange={(v) => {
							if (value === undefined) setOwn(v);
							onValueChange?.(v);
						}}
					/>
					{marks && marks.length > 0 && (
						<div
							data-slot="slider-marks"
							aria-hidden
							className={cn("relative mt-1 h-4", disabled && "opacity-50")}
						>
							{marks.map((m) => {
								const p = Math.min(1, Math.max(0, (m.value - min) / span));
								return (
									<span
										key={m.value}
										className="absolute top-0 -translate-x-1/2 whitespace-nowrap font-mono text-xs text-text-muted tabular-nums"
										style={{ left: `calc(${p * 100}% + ${(0.5 - p) * thumb}px)` }}
									>
										{m.label ?? fmt(m.value)}
									</span>
								);
							})}
						</div>
					)}
				</div>
				{showValue && (
					<span
						data-slot="slider-value"
						className={cn(
							"shrink-0 self-start font-mono text-sm text-text-primary tabular-nums leading-5",
							disabled && "opacity-50",
						)}
					>
						{shown.map(fmt).join(" - ")}
					</span>
				)}
			</div>
		</div>
	);
}

/** The bare Radix slider: track, range fill and one thumb per value. */
function SliderTrack({
	className,
	size = "md",
	defaultValue,
	value,
	min = 0,
	max = 100,
	thumbProps,
	thumbLabels,
	orientation = "horizontal",
	...props
}: Omit<SliderProps, "range" | "marks" | "formatValue" | "showValue">) {
	// Thumb count comes from the initial value shape; a single-thumb slider
	// still renders one thumb even when neither prop is passed.
	const values = value ?? defaultValue ?? [min];
	return (
		<SliderPrimitive.Root
			data-slot="slider"
			className={cn(sliderVariants({ size, orientation }), className)}
			orientation={orientation}
			defaultValue={defaultValue}
			value={value}
			min={min}
			max={max}
			{...props}
		>
			<SliderPrimitive.Track
				data-slot="slider-track"
				className={cn(
					"relative grow overflow-hidden rounded-full bg-bg-press",
					sliderTrackSizes[size ?? "md"],
				)}
			>
				<SliderPrimitive.Range
					data-slot="slider-range"
					className={cn(
						"absolute bg-accent",
						"data-[orientation=horizontal]:h-full data-[orientation=vertical]:w-full",
					)}
				/>
			</SliderPrimitive.Track>
			{values.map((_, i) => (
				<SliderPrimitive.Thumb
					// biome-ignore lint/suspicious/noArrayIndexKey: thumb count is fixed.
					key={i}
					{...thumbProps}
					aria-label={thumbLabels?.[i] ?? thumbProps?.["aria-label"]}
					data-slot="slider-thumb"
					className={cn(
						"block shrink-0 rounded-full bg-bg-surface border-2 border-border-strong",
						"cursor-default",
						// Touch: a 44px tap area around the thumb, unseen (the control
						// hit area, lib/recipes.ts). It sits inside the root, so a tap on it still reaches
						// the root's own pointer handling.
						control.hit,
						"transition-transform duration-fast ease-out",
						"hover:border-accent",
						"data-[state=active]:bg-accent data-[state=active]:border-accent data-[state=active]:scale-110",
						"focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg-canvas",
						"disabled:pointer-events-none",
						sliderThumbSizes[size ?? "md"],
					)}
				/>
			))}
		</SliderPrimitive.Root>
	);
}

export { sliderVariants };
