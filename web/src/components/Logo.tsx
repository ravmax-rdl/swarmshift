import mark from "@/assets/logo-mark.svg?raw";

// The Figma file's Logo/Mark ("Maze v2"); its fill follows text/primary, so it inverts in dark.
const MARK = mark.replace('fill="#0A0A0A"', 'fill="currentColor"');

export function LogoMark({ size = 24 }: { size?: number }) {
  return (
    <span
      aria-hidden
      className="inline-block shrink-0 text-fg [&>svg]:size-full"
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: MARK }}
    />
  );
}

// Logo/Lockup: the mark and the Swarmshift wordmark in Heading/14, 8 px apart.
export function LogoLockup() {
  return (
    <span className="inline-flex shrink-0 items-center gap-2">
      <LogoMark />
      <span className="type-heading-14 text-fg">Swarmshift</span>
    </span>
  );
}
