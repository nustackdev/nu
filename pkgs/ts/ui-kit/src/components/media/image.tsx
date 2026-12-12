// Image primitive.
//
// Thin <img> wrapper with radius + fit + aspect ratio + loading placeholder.
// Lazy by default: the browser fetches it only as it nears the viewport.
// Pass loading="eager" for an image that must show on first paint.
// Alt is required in the prop type per a11y.md §7.

import type * as React from "react";

import { cn } from "../../lib/utils";

export const RADIUS_CLASSES = {
	none: "rounded-none",
	sm: "rounded-sm",
	md: "rounded-md",
	lg: "rounded-lg",
	full: "rounded-full",
} as const;

const FIT_CLASSES = {
	cover: "object-cover",
	contain: "object-contain",
	fill: "object-fill",
	none: "object-none",
	"scale-down": "object-scale-down",
} as const;

export interface ImageProps
	extends Omit<React.ImgHTMLAttributes<HTMLImageElement>, "alt"> {
	alt: string;
	radius?: keyof typeof RADIUS_CLASSES;
	fit?: keyof typeof FIT_CLASSES;
	// aspectRatio accepts a CSS aspect ratio string (e.g. "16 / 9", "1 / 1")
	// so callers can preserve layout while the image loads.
	aspectRatio?: string;
}

function Image({
	className,
	alt,
	radius = "md",
	fit = "cover",
	aspectRatio,
	style,
	...props
}: ImageProps) {
	return (
		<img
			data-slot="image"
			alt={alt}
			loading="lazy"
			decoding="async"
			className={cn(
				"block max-w-full bg-bg-hover",
				RADIUS_CLASSES[radius],
				FIT_CLASSES[fit],
				className,
			)}
			style={{
				aspectRatio,
				...style,
			}}
			{...props}
		/>
	);
}

export { Image };
