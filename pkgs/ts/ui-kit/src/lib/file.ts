// File facts shared by the file display (media/file) and the file picker
// (capture/file-input): a mime type's glyph and short label, the name a url
// ends in, and what an `accept` list takes.

import {
	FileArchive,
	FileAudio,
	FileCode,
	File as FileIcon,
	FileImage,
	FileSpreadsheet,
	FileText,
	FileVideo,
	type LucideIcon,
} from "lucide-react";

import { formatBytes } from "./count";

const ARCHIVES = ["zip", "x-tar", "gzip", "x-7z-compressed", "x-rar-compressed", "x-bzip2"];
const SHEETS = ["csv", "vnd.ms-excel", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"];
const CODE = ["json", "javascript", "x-python", "xml", "x-sh", "toml", "yaml", "x-yaml"];

/** The glyph for a mime type: its kind's file icon, a plain file when unknown. */
export function mimeGlyph(mime: string): LucideIcon {
	const [kind = "", sub = ""] = mime.toLowerCase().split(";", 1)[0].trim().split("/");
	if (kind === "image") return FileImage;
	if (kind === "video") return FileVideo;
	if (kind === "audio") return FileAudio;
	if (SHEETS.includes(sub) || sub === "tab-separated-values") return FileSpreadsheet;
	if (ARCHIVES.includes(sub)) return FileArchive;
	if (CODE.includes(sub)) return FileCode;
	if (kind === "text" || sub === "pdf" || sub === "markdown") return FileText;
	return FileIcon;
}

/** The last path segment of `src`, decoded, without query or hash; "" when there is none. */
export function srcFileName(src: string): string {
	const path = src.split(/[?#]/, 1)[0] ?? "";
	const last = path.slice(path.lastIndexOf("/") + 1);
	try {
		return decodeURIComponent(last);
	} catch {
		return last;
	}
}

/** A short type label: the mime's subtype upper cased (PDF, PNG), "" without one. */
export function mimeLabel(mime: string): string {
	const sub = mime.toLowerCase().split(";", 1)[0].trim().split("/")[1] ?? "";
	if (!sub) return "";
	const tail = sub.split(/[.+-]/).filter(Boolean).at(-1) ?? sub;
	return tail.length <= 5 ? tail.toUpperCase() : "";
}

/** Whether `file` matches an `accept` list (`.csv`, `image/*`, `text/plain`). */
export function accepts(file: { name: string; type: string }, accept: string): boolean {
	const rules = acceptRules(accept);
	if (rules.length === 0) return true;
	const name = file.name.toLowerCase();
	const type = file.type.toLowerCase();
	return rules.some((rule) => {
		if (rule.startsWith(".")) return name.endsWith(rule);
		if (rule.endsWith("/*")) return type.startsWith(rule.slice(0, -1));
		return type === rule;
	});
}

function acceptRules(accept: string): string[] {
	return accept
		.split(",")
		.map((r) => r.trim().toLowerCase())
		.filter(Boolean);
}

const KINDS: Record<string, string> = {
	"image/*": "Images",
	"video/*": "Videos",
	"audio/*": "Audio",
	"text/*": "Text files",
	"text/plain": "Text files",
};

/** A rule as people say it: `.csv` and `text/csv` are CSV, `image/*` is Images. */
function kindOf(rule: string): string {
	if (KINDS[rule]) return KINDS[rule];
	if (rule.startsWith(".")) return rule.slice(1).toUpperCase();
	const sub = rule.split("/")[1] ?? rule;
	return (sub.split(/[.+]/).at(-1) ?? sub).replace(/^x-/, "").toUpperCase();
}

/** What a zone takes, in a few words: "CSV, up to 20 MB", "Images", "Any file". */
export function acceptHint(accept: string, maxSize?: number | null): string {
	const kinds = [...new Set(acceptRules(accept).map(kindOf))];
	const what =
		kinds.length === 0
			? "Any file"
			: kinds.length === 1
				? kinds[0]
				: `${kinds.slice(0, -1).join(", ")} or ${kinds.at(-1)}`;
	return maxSize != null && maxSize >= 0 ? `${what}, up to ${formatBytes(maxSize)}` : what;
}
