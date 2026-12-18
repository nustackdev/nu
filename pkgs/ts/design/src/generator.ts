// The build-time API: the color generator, the foundations, the document and the emitters. Never for a browser.

export { checkColor } from "./color/check.ts";
export { buildColor, ramps } from "./color/index.ts";
export { ROLES } from "./color/roles.ts";
export { buildDocument } from "./document/index.ts";
export { emitAll } from "./emit/index.ts";
export { foundations } from "./foundations/index.ts";
export * from "./types.ts";
