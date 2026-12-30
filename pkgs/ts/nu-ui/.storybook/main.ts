// Storybook for @nustackdev/nu-ui: the nodes, drawn from frames the way nudle
// draws them. The components have their own stories in softstone.

import type { StorybookConfig } from "@storybook/react-vite";
import tailwindcss from "@tailwindcss/vite";
import { mergeConfig } from "vite";

const config: StorybookConfig = {
	stories: ["../src/stories/**/*.stories.@(ts|tsx)"],
	addons: ["@storybook/addon-docs", "@storybook/addon-a11y", "@storybook/addon-themes"],
	framework: {
		name: "@storybook/react-vite",
		options: {},
	},
	core: { disableTelemetry: true },
	typescript: {
		reactDocgen: "react-docgen-typescript",
	},
	viteFinal: (base) => mergeConfig(base, { plugins: [tailwindcss()] }),
};

export default config;
