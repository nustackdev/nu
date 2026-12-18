// The color checker, shared by the build (which refuses to write outputs) and the tests: every rule holds, every
// opaque value sits in its sub-sphere, every role resolves.
import type { ColorModel, ModeId } from "../types.ts";
import { get } from "./engine.ts";

export type CheckKind = "rule" | "tube" | "role";

export interface CheckFailure {
	kind: CheckKind;
	domain: string;
	mode: ModeId;
	message: string;
}

/** Every failure in the model, or in one domain and mode. Call on the model buildColor() just returned. */
export function checkColor(
	model: ColorModel,
	only: { domain?: string; mode?: ModeId } = {},
): CheckFailure[] {
	const out: CheckFailure[] = [];
	for (const d of model.domains) {
		if (only.domain && d.name !== only.domain) continue;
		for (const m of model.modes) {
			if (only.mode && m !== only.mode) continue;
			const fail = (kind: CheckKind, message: string) =>
				out.push({ kind, domain: d.name, mode: m, message: `${d.name} ${m}: ${message}` });
			for (const r of d.rules) {
				const x = r.check(m);
				if (!x.ok) fail("rule", `"${r.text}" -> ${x.value}`);
			}
			for (const g of d.groups[m])
				for (const it of g.items) {
					if (!it.hex) continue;
					const t = model.inTube(g.sub, it.hex);
					if (!t.ok) fail("tube", `${d.name}-${g.sub}-${it.idx} ${it.hex}: ${t.why}`);
				}
			for (const r of d.roles) {
				const [dom, sub, idx] = r.ref;
				try {
					get(dom, m, sub, idx);
				} catch (e) {
					fail("role", `role ${r.role} -> ${r.ref.join("-")}: ${(e as Error).message}`);
				}
			}
		}
	}
	return out;
}
