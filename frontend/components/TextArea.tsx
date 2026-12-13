// A labelled multi-line text box with a "12/160" character counter.
import { inputStyles } from "@/components/TextInput";

type Props = {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  maxLength: number;
};

export default function TextArea({ id, label, value, onChange, maxLength }: Props) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <span className="text-xs text-muted">
          {value.length}/{maxLength}
        </span>
      </div>
      <textarea
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        maxLength={maxLength}
        rows={3}
        className={`${inputStyles} resize-none`}
      />
    </div>
  );
}
