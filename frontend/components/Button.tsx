// The one button style used on every page.
// variant = colour, size = "md" (forms) or "sm" (inside lists), icon = optional lucide icon.
import type { LucideIcon } from "lucide-react";
import { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "success" | "danger";
type Size = "md" | "sm";

// Theme colours (bg-primary, border-line...) come from app/globals.css
const VARIANTS: Record<Variant, string> = {
  primary: "bg-primary text-on-primary hover:bg-primary-hover",
  secondary: "border border-line bg-surface text-ink hover:bg-subtle",
  success: "bg-emerald-700 text-white hover:bg-emerald-800",
  danger: "bg-red-600 text-white hover:bg-red-700",
};

const SIZES: Record<Size, string> = {
  md: "gap-2 px-4 py-2 text-sm",
  sm: "gap-1.5 px-3 py-1.5 text-xs",
};

// Also used to style a <Link> so it looks exactly like a button
export function buttonStyles(variant: Variant = "primary", size: Size = "md"): string {
  return `inline-flex items-center justify-center rounded-lg font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${SIZES[size]}`;
}

// ...rest = every normal <button> prop (onClick, disabled, type, ...)
type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: Size;
  icon?: LucideIcon;
};

export default function Button({
  variant = "primary",
  size = "md",
  icon: Icon,
  className = "",
  type = "button",
  children,
  ...rest
}: Props) {
  // type="button" by default, so a button inside a form only submits when we say type="submit"
  return (
    <button type={type} className={`${buttonStyles(variant, size)} ${className}`} {...rest}>
      {/* aria-hidden: the icon is decoration, the text is the button's name */}
      {Icon && <Icon size={size === "sm" ? 14 : 16} aria-hidden="true" />}
      {children}
    </button>
  );
}
