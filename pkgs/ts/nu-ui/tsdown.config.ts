import { defineConfig } from "tsdown";

// One file out per file in, so the two entries share one tree store, and an app
// bundler drops what it does not use. Dependencies are never inlined: one that
// ends up in the output, types included, fails the build.
//
// The styles are built after this by Tailwind (`npm run build:css`), since this
// build starts by emptying dist/.
export default defineConfig({
	entry: ["src/index.ts", "src/nodes/index.ts"],
	format: "esm",
	platform: "browser",
	target: "es2022",
	unbundle: true,
	dts: true,
	sourcemap: true,
	deps: { onlyBundle: [] },
	outputOptions: {
		// React Server Components: whatever renders or holds state runs on the client.
		banner: ({ fileName, imports }) =>
			fileName.endsWith(".js") && imports.some((id) => id === "react" || id.startsWith("react/"))
				? '"use client";'
				: "",
	},
});
