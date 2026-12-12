// DateRangePicker: a span of days, the DatePicker's trigger and calendar in
// range mode. Two months side by side on desktop; in touch mode one month in
// a bottom sheet with a Done button, since a pick does not close it.

import { format as formatDate } from "date-fns";
import * as React from "react";
import { type DateRange, DayPicker } from "react-day-picker";

import { useTouch } from "../../lib/touch";
import { Button } from "../actions/button";
import { BottomSheetFooter } from "../touch/bottom-sheet";
import {
	Clearable,
	clearKeys,
	type DatePickerBaseProps,
	dayPickerClassNames,
	dayPickerComponents,
	PickerContent,
	PickerRoot,
	TriggerSurface,
	touchDayPickerClassNames,
} from "./date-picker";

export interface DateRangePickerProps extends DatePickerBaseProps {
	value?: DateRange | null;
	onValueChange?: (value: DateRange | null) => void;
	defaultValue?: DateRange | null;
	min?: Date;
	max?: Date;
}

export function DateRangePicker({
	value: valueProp,
	defaultValue = null,
	onValueChange,
	variant,
	size,
	invalid,
	disabled,
	placeholder = "Pick a range",
	format = "PP",
	className,
	min,
	max,
	id,
	name,
	"aria-label": ariaLabel,
	triggerProps,
	clearable = false,
	clearLabel = "Clear range",
	onOpenChange,
}: DateRangePickerProps) {
	const [internal, setInternal] = React.useState<DateRange | null>(defaultValue);
	const value = valueProp === undefined ? internal : valueProp;
	const [open, setOpenState] = React.useState(false);
	const setOpen = (next: boolean) => {
		setOpenState(next);
		onOpenChange?.(next);
	};

	const setValue = (next: DateRange | null) => {
		if (valueProp === undefined) setInternal(next);
		onValueChange?.(next);
	};

	const renderLabel = () => {
		if (!value?.from) return placeholder;
		if (!value.to) return formatDate(value.from, format);
		return `${formatDate(value.from, format)} - ${formatDate(value.to, format)}`;
	};

	const empty = !value?.from;
	const clearing = clearable && !empty && !disabled;
	const clear = clearing ? () => setValue(null) : null;

	const touch = useTouch();
	const picker = (
		<PickerRoot touch={touch} open={open} onOpenChange={setOpen}>
			<TriggerSurface
				variant={variant}
				size={size}
				invalid={invalid}
				disabled={disabled}
				className={className}
				label={renderLabel()}
				empty={empty}
				id={id}
				ariaLabel={ariaLabel}
				name={name}
				open={open}
				triggerProps={clearKeys(triggerProps, clear)}
				clearing={clearing}
			/>
			<PickerContent
				touch={touch}
				slot="date-range-picker-content"
				label={ariaLabel ?? placeholder}
			>
				<DayPicker
					mode="range"
					numberOfMonths={touch ? 1 : 2}
					selected={value ?? undefined}
					defaultMonth={value?.from}
					onSelect={(next) => setValue(next ?? null)}
					disabled={
						min || max
							? [...(min ? [{ before: min }] : []), ...(max ? [{ after: max }] : [])]
							: undefined
					}
					classNames={touch ? touchDayPickerClassNames : dayPickerClassNames}
					components={dayPickerComponents}
				/>
				{touch ? (
					<BottomSheetFooter className="w-full">
						<Button size="lg" onClick={() => setOpen(false)}>
							Done
						</Button>
					</BottomSheetFooter>
				) : null}
			</PickerContent>
		</PickerRoot>
	);
	if (!clearable) return picker;
	return (
		<Clearable show={clearing} label={clearLabel} size={size} onClear={() => setValue(null)}>
			{picker}
		</Clearable>
	);
}
