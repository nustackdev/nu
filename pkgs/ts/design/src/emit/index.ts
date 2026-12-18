// Every output, as file path (relative to the package root) to content. The build writes them; the tests compare.

import type { TokenDocument } from "../types.ts";
import { emitCss } from "./css.ts";
import { emitDtcg } from "./dtcg.ts";
import { emitTailwind, emitTailwindStrict } from "./tailwind.ts";
import { emitTs } from "./ts.ts";
import { emitValues } from "./values.ts";

export { emitCss, redeclared } from "./css.ts";
export { emitDtcg, RESOLVER_FILE, tokensFile } from "./dtcg.ts";
export { cssName } from "./format.ts";
export { emitTailwind, emitTailwindStrict, STRICT_RESETS } from "./tailwind.ts";
export { emitTs } from "./ts.ts";
export { emitValues } from "./values.ts";

export const TOKENS_DIR = "generated/tokens";

export function emitAll(doc: TokenDocument): Record<string, string> {
	const out: Record<string, string> = {};
	for (const [file, content] of Object.entries(emitDtcg(doc)))
		out[`${TOKENS_DIR}/${file}`] = content;
	out["generated/tokens.css"] = emitCss(doc);
	out["generated/tailwind.css"] = emitTailwind(doc);
	out["generated/tailwind.strict.css"] = emitTailwindStrict(doc);
	out["generated/values.md"] = emitValues(doc);
	out["src/generated/tokens.ts"] = emitTs(doc);
	return out;
}
