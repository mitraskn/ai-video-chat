// Round avatar showing the first letter of the name
// (yellow in the light theme, violet in the dark theme).
type Props = {
  name: string;
  size?: "sm" | "lg" | "xl"; // xl = call screen
};

export default function Avatar({ name, size = "sm" }: Props) {
  const letter = name.trim().charAt(0).toUpperCase() || "?";
  const SIZES = {
    sm: "h-10 w-10 text-base",
    lg: "h-20 w-20 text-3xl",
    xl: "h-24 w-24 text-4xl sm:h-32 sm:w-32 sm:text-5xl",
  };
  const sizeClass = SIZES[size];
  return (
    // aria-hidden: the name is already written next to it, so screen readers skip the letter
    <div
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center rounded-full border border-line bg-accent font-semibold text-on-accent ${sizeClass}`}
    >
      {letter}
    </div>
  );
}
