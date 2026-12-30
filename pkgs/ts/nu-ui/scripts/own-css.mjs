// Takes out of dist/styles.css every class softstone's css already has.
//
// Both files go into the `utilities` layer, ours second. A plain class there
// again (`flex`) would land after softstone's own `sm:hidden` and win over it,
// so a class both use has to stay where softstone put it.

import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import postcss from "postcss";

const own = new URL("../dist/styles.css", import.meta.url);
const softstone = new URL("components.css", import.meta.resolve("@softstone/ui/styles.css"));

// What a node of the css brings: the classes of a rule, an @property, or one
// variable. The class name says it all, two versions of Tailwind can write the
// same class in two shapes.
function namesOf(node) {
	if (node.type === "atrule") return node.name === "property" ? [`@property ${node.params}`] : [];
	if (node.type === "decl") return node.prop.startsWith("--") ? [node.prop] : [];
	return node.type === "rule" ? (node.selector.match(/\.(?:\\.|[\w-])+/g) ?? []) : [];
}

const theirs = new Set();
postcss.parse(readFileSync(softstone, "utf8")).walk((node) => {
	for (const name of namesOf(node)) theirs.add(name);
});

const css = postcss.parse(readFileSync(own, "utf8"));
const decided = new Set();
css.walk((node) => {
	if (decided.has(node.parent)) {
		decided.add(node);
		return;
	}
	const names = namesOf(node);
	if (names.length === 0) return;
	decided.add(node);
	if (names.every((name) => theirs.has(name))) node.remove();
});
for (let left = true; left; ) {
	left = false;
	css.walk((node) => {
		if (node.nodes?.length !== 0) return;
		node.remove();
		left = true;
	});
}
writeFileSync(own, css.toString());
console.log(`${fileURLToPath(own)}: ${(css.toString().length / 1024).toFixed(1)} kB of our own`);
