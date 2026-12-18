// The color checker, shared by the build (which refuses to write outputs) and the tests: every rule holds, every
// opaque value sits in its sub-sphere, every role from the formula resolves.
import type { ColorModel, ColorRole, ModeId } from "../types.ts";
import { ROLES } from "./roles.ts";

export type CheckKind = "rule" | "tube" | "role";

export interface CheckFailure {
	kind: CheckKind;
	/** The domain a rule or value belongs to; for a role, the domain of its address. */
	domain: string;
	mode: ModeId;
	message: string;
}

/** Whether the model has an item at a role's address in a mode. */
function resolves(model: ColorModel, role: ColorRole, mode: ModeId): boolean {
	const [dom, sub, idx] = role.ref;
	const d = model.domains.find((x) => x.name === dom);
	return !!d?.groups[mode].some(
		(g) => g.sub === sub && g.items.some((it) => String(it.idx) === idx),
	);
}

/** Every failure in the model, or in one domain and mode. Call on the model buildColor() just returned. */
export function checkColor(
	model: ColorModel,
	only: { domain?: string; mode?: ModeId } = {},
	roles: readonly ColorRole[] = ROLES,
): CheckFailure[] {
	const out: CheckFailure[] = [];
	for (const m of model.modes) {
		if (only.mode && m !== only.mode) continue;
		for (const d of model.domains) {
			if (only.domain && d.name !== only.domain) continue;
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
		}
		for (const r of roles) {
			const [dom] = r.ref;
			if (only.domain && dom !== only.domain) continue;
			if (!resolves(model, r, m))
				out.push({
					kind: "role",
					domain: dom,
					mode: m,
					message: `role ${r.name} ${m}: no address ${r.ref.join(" · ")}`,
				});
		}
	}
	return out;
}
