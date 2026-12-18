// node scripts/build.ts: builds color, the foundations and the document, checks color, then writes every output.
// A failing rule, a value outside its sub-sphere or a broken role writes nothing and exits non-zero.

import { mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { checkColor } from "../src/color/check.ts";
import { buildColor } from "../src/color/index.ts";
import { buildDocument } from "../src/document/index.ts";
import { emitAll, TOKENS_DIR } from "../src/emit/index.ts";
import { foundations } from "../src/foundations/index.ts";

const ROOT = join(import.meta.dirname, "..");
const color = buildColor();
const failures = checkColor(color);
if (failures.length) {
	for (const f of failures) console.error(`${f.kind}  ${f.message}`);
	console.error(`build: ${failures.length} color check(s) failed, nothing written`);
	process.exit(1);
}
const outputs = emitAll(buildDocument(color, foundations));

// A set that no longer exists must not linger next to the resolver.
const tokensDir = join(ROOT, TOKENS_DIR);
mkdirSync(tokensDir, { recursive: true });
for (const f of readdirSync(tokensDir))
	if (!(`${TOKENS_DIR}/${f}` in outputs)) rmSync(join(tokensDir, f));

for (const [rel, content] of Object.entries(outputs)) {
	const file = join(ROOT, rel);
	mkdirSync(dirname(file), { recursive: true });
	writeFileSync(file, content);
	console.log(`${rel}  ${(Buffer.byteLength(content) / 1024).toFixed(1)} KB`);
}
