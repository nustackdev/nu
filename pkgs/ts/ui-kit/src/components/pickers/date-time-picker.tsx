// DateTimePicker = DatePicker + TimePicker on one row, one Date value. A
// calendar pick and a clear are finished changes (`onValueCommit`); typing in
// the time field only moves the value (`onValueChange`), the caller commits
// on blur.

import * as React from "react";

import { cn } from "../../lib/utils";
import { DatePicker, type DatePickerProps } from "./date-picker";
import { parseTime, TimePicker, type TimePickerProps, timeOf } from "./time-picker";

export interface DateTimePickerProps
	extends Pick<
		DatePickerProps,
		"variant" | "size" | "invalid" | "disabled" | "placeholder" | "format" | "id" | "name"
	> {
	value?: Date | null;
	defaultValue?: Date | null;
	/** Every move of the value, typing in the time field included. */
	onValueChange?: (value: Date | null) => void;
	/** A finished change: a calendar pick or a clear. */
	onValueCommit?: (value: Date | null) => void;
	min?: Date;
	max?: Date;
	/** The time field takes no typing; the calendar stays shut. */
	readOnly?: boolean;
	/** A clear button on the date part while there is a value; it clears both. */
	clearable?: boolean;
	clearLabel?: string;
	className?: string;
	"aria-label"?: string;
	/** More props for the date trigger button (aria, a key handler, autofocus). */
	triggerProps?: React.ComponentProps<"button">;
	/** More props for the time input (aria, blur and key handlers). */
	timeProps?: Omit<TimePickerProps, "value" | "defaultValue" | "onValueChange" | "size">;
}

/** Midnight-free day compare: the same calendar day. */
function sameDay(a: Date, b: Date): boolean {
	return (
		a.getFullYear() === b.getFullYear() &&
		a.getMonth() === b.getMonth() &&
		a.getDate() === b.getDate()
	);
}

function withTime(day: Date, time: string): Date {
	const [h, m, s] = parseTime(time) ?? [0, 0, 0];
	return new Date(day.getFullYear(), day.getMonth(), day.getDate(), h, m, s);
}

export function DateTimePicker({
	value: valueProp,
	defaultValue = null,
	onValueChange,
	onValueCommit,
	variant,
	size = "md",
	invalid,
	disabled,
	readOnly,
	placeholder = "Pick a date",
	format,
	min,
	max,
	id,
	name,
	clearable = false,
	clearLabel = "Clear date and time",
	className,
	"aria-label": ariaLabel,
	triggerProps,
	timeProps,
}: DateTimePickerProps) {
	const [internal, setInternal] = React.useState<Date | null>(defaultValue);
	const value = valueProp === undefined ? internal : valueProp;

	// The time field's draft: a time typed before any date, or an emptied
	// field, stays here; the value moves only with a date and a whole time.
	const shown = value ? timeOf(value) : "";
	const [time, setTime] = React.useState(shown);
	React.useEffect(() => {
		setTime(shown);
	}, [shown]);

	const setValue = (next: Date | null, commit: boolean) => {
		if (valueProp === undefined) setInternal(next);
		onValueChange?.(next);
		if (commit) onValueCommit?.(next);
	};

	// With no time yet, a pick on the first allowed day starts at the earliest allowed time.
	const firstTime = (d: Date) => (min && sameDay(d, min) ? timeOf(min) : "");

	return (
		// A fluid row: the time drops under the date when the row cannot hold
		// a readable date beside it, rather than squeezing the date to nothing.
		<div
			data-slot="date-time-picker"
			className={cn("flex w-full flex-wrap items-center gap-2", className)}
		>
			<div className="min-w-32 flex-[1_1_9rem]">
				<DatePicker
					id={id}
					name={name}
					variant={variant}
					size={size}
					invalid={invalid}
					disabled={disabled || readOnly}
					placeholder={placeholder}
					format={format}
					min={min}
					max={max}
					aria-label={ariaLabel}
					clearable={clearable}
					clearLabel={clearLabel}
					triggerProps={triggerProps}
					value={value}
					onValueChange={(next) => {
						if (!next) {
							setTime("");
							setValue(null, true);
							return;
						}
						// A pick keeps the time already there, or the draft, or midnight.
						setValue(withTime(next, time || (value ? timeOf(value) : "") || firstTime(next)), true);
					}}
				/>
			</div>
			<TimePicker
				aria-label="Time"
				{...timeProps}
				wrapperClassName={cn("w-32 shrink-0", timeProps?.wrapperClassName)}
				size={size}
				invalid={invalid}
				disabled={disabled}
				readOnly={readOnly}
				min={value && min && sameDay(value, min) ? timeOf(min) : timeProps?.min}
				max={value && max && sameDay(value, max) ? timeOf(max) : timeProps?.max}
				value={time}
				onValueChange={(next) => {
					setTime(next);
					if (value && parseTime(next)) setValue(withTime(value, next), false);
				}}
				onValueCommit={(next) => {
					// The touch sheet shutting on a new time: a finished change.
					if (value && parseTime(next)) setValue(withTime(value, next), true);
					timeProps?.onValueCommit?.(next);
				}}
				onBlur={(e) => {
					// An emptied field goes back to the value's time once you leave it.
					setTime(shown);
					timeProps?.onBlur?.(e);
				}}
			/>
		</div>
	);
}
