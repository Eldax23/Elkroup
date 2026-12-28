import { useId } from 'react';

// a scalloped edge under a colored section , like the trim of a blanket
export function Scallops({ color }: { color: string }) {
  const id = useId();
  return (
    <svg width="100%" height="28" aria-hidden="true">
      <defs>
        <pattern id={id} width="56" height="28" patternUnits="userSpaceOnUse">
          <path d="M0 0h56a28 28 0 0 1-56 0z" fill={color} />
        </pattern>
      </defs>
      <rect width="100%" height="28" fill={`url(#${id})`} />
    </svg>
  );
}
