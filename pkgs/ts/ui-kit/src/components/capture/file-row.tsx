// FileRow: one file once handed to a FileInput. The row shows a file's name
// and size and a small mark for its state. No progress bar: how a transfer
// is drawn is the app's call. A file that can no longer be read (changed on
// disk after the pick) is struck through and asks to be picked again.
//
// The same body draws inside a single FileInput's frame, in the zone's place.

import { Check, File as FileIcon, TriangleAlert, Upload, X } from "lucide-react";
import type * as React from "react";
import { formatBytes } from "../../lib/count";
import { cn } from "../../lib/utils";
import { IconButton } from "../actions/icon-button";

/** Where a file stands: handed over, on its way, at the server, or failed. */
export type FileState = "picked" | "pulling" | "landed" | "failed";

// Color is never the only signal: each mark has its own glyph and a word.
// Sending is live, so it is Starlight; Afterglow is kept for acting.
const MARKS: Record<FileState, { icon: React.ReactNode; label: string; className: string }> = {
	picked: { icon: <FileIcon aria-hidden />, label: "Picked", className: "text-text-muted" },
	pulling: { icon: <Upload aria-hidden />, label: "Sending", className: "text-accent-2" },
	landed: { icon: <Check aria-hidden />, label: "Sent", className: "text-status-ok" },
	failed: { icon: <TriangleAlert aria-hidden />, label: "Failed", className: "text-status-danger" },
};

/** The mark, the name and the size, and the line a file changed on disk adds. */
export function FileRowBody({
	name,
	size,
	state = "picked",
	error = "",
	compact = true,
	framed = false,
}: Pick<FileRowProps, "name" | "size" | "state" | "error"> & {
	compact?: boolean;
	framed?: boolean;
}) {
	const mark = MARKS[state] ?? MARKS.picked;
	const gone = error === "unreadable";
	return (
		<span
			// In a list the `<li>` is the row; in the frame this is.
			data-slot={framed ? "file-row" : undefined}
			data-state={framed ? state : undefined}
			className="flex min-w-0 flex-1 items-center gap-2"
		>
			<span
				className={cn(
					"flex shrink-0 [&_svg]:shrink-0",
					compact ? "[&_svg]:size-3.5" : "[&_svg]:size-4",
					mark.className,
				)}
				title={mark.label}
			>
				{mark.icon}
				<span className="sr-only">{mark.label}</span>
			</span>
			<span className="flex min-w-0 flex-1 flex-col">
				<span className="flex min-w-0 items-baseline gap-2">
					<span
						className={cn("truncate text-text-primary", gone && "line-through text-text-secondary")}
						title={name}
					>
						{name}
					</span>
					<span
						className={cn("shrink-0 text-text-muted tabular-nums", compact ? "text-xs" : "text-sm")}
					>
						{formatBytes(size)}
					</span>
				</span>
				{gone ? (
					<span className="text-xs text-status-danger">
						Changed on disk since it was picked. Pick it again.
					</span>
				) : null}
			</span>
		</span>
	);
}

export interface FileRowProps extends React.ComponentProps<"li"> {
	name: string;
	/** The file's size in bytes. */
	size: number;
	state?: FileState;
	/** The last failure's code, "" when none. `unreadable` strikes the row. */
	error?: string;
	/** Draws a remove button that calls this. */
	onRemove?: () => void;
	disabled?: boolean;
}

/** One file in a list: name, size, a state mark, and a remove button when asked. */
export function FileRow({
	name,
	size,
	state = "picked",
	error = "",
	onRemove,
	disabled = false,
	className,
	...props
}: FileRowProps) {
	return (
		// 28 high, a dense list row: a 20px remove button with 4px around it.
		<li
			data-slot="file-row"
			data-state={state}
			className={cn(
				"flex min-h-7 items-center gap-2 rounded-md py-1 pl-2 pr-1 text-sm",
				disabled && "opacity-50",
				className,
			)}
			{...props}
		>
			<FileRowBody name={name} size={size} state={state} error={error} />
			{onRemove ? (
				<IconButton
					variant="ghost"
					size="xs"
					ring="inset"
					aria-label={`Remove ${name}`}
					disabled={disabled}
					className={cn(disabled && "disabled:opacity-100")}
					onClick={onRemove}
				>
					<X aria-hidden />
				</IconButton>
			) : null}
		</li>
	);
}
