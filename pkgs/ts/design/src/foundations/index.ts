// Every foundation other than color, in the docs' order. Elevation takes the color model.

import type { FoundationSource } from "../types.ts";
import { elevation } from "./elevation.ts";
import { iconography } from "./iconography.ts";
import { input } from "./input.ts";
import { motion } from "./motion.ts";
import { shape } from "./shape.ts";
import { space } from "./space.ts";
import { typography } from "./typography.ts";

export const foundations: FoundationSource[] = [
	typography,
	space,
	shape,
	elevation,
	iconography,
	motion,
	input,
];

export { elevation, iconography, input, motion, shape, space, typography };
