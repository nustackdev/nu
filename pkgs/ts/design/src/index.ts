// The public API for products: the generated tokens and the types. It never reaches the generator, so a
// browser bundle that imports it carries values only. Build tools import "@nustackdev/design/generator".

export * from "./generated/tokens.ts";
export { sampledRamp } from "./ramp.ts";
export * from "./types.ts";
