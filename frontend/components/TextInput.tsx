// A labelled text input. The <label htmlFor> links the label to the input,
// so clicking the label focuses it (and tests can find it by its label).
type Props = {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
  autoComplete?: string;
  required?: boolean; // false for optional fields like city
  maxLength?: number;
};

// Shared with TextArea and the friends search box
export const inputStyles =
  "rounded-lg border border-field bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted focus:border-primary focus:ring-2 focus:ring-primary/30 focus:outline-none";

export default function TextInput({
  id,
  label,
  value,
  onChange,
  type = "text",
  autoComplete,
  required = true,
  maxLength,
}: Props) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        required={required}
        maxLength={maxLength}
        className={inputStyles}
      />
    </div>
  );
}
