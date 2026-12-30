// Reading an href against the page. An empty or unparseable one names nothing.

/** `_blank` or the page's own tab; anything off the wire that is not `_blank` stays. */
export function normTarget(target: string | null | undefined): "_self" | "_blank" {
	return target === "_blank" ? "_blank" : "_self";
}

/** `href` resolved against the page, or null for an empty or unparseable one. */
export function resolveHref(href: string): URL | null {
	if (href === "") return null;
	try {
		return new URL(href, window.location.href);
	} catch {
		return null;
	}
}

/** Whether `href` is a page of this app: same origin as the page. */
export function sameOrigin(href: string): boolean {
	const url = resolveHref(href);
	return url !== null && url.origin === window.location.origin;
}

/** Whether `href` names another host, the case a link marks as external. */
export function crossHost(href: string): boolean {
	const url = resolveHref(href);
	return url !== null && url.host !== "" && url.host !== window.location.host;
}
