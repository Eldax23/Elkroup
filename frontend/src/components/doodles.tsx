// small drawings , they don't mean anything so screen readers skip them
type Props = { className?: string };

export function Yarn({ className }: Props) {
  return (
    <svg className={className} width="112" height="100" viewBox="0 0 112 100" fill="none" aria-hidden="true">
      <path d="M70 82c18 14 28-6 40 6" stroke="#d63b1f" strokeWidth="5" strokeLinecap="round" />
      <circle cx="44" cy="46" r="40" fill="#f0603f" />
      <path d="M14 28c22 4 44 24 50 52M26 13c24 6 46 28 54 52M6 50c18 0 34 14 40 35M46 7c16 6 30 20 37 36M12 70c8-26 32-48 60-52" stroke="#ffc2b0" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}

export function Bone({ className }: Props) {
  return (
    <svg className={className} width="118" height="58" viewBox="0 0 118 58" aria-hidden="true">
      <path d="M27 19C28 6 10-1 5 11-2 22 8 27 12 29 5 32-1 40 7 49c9 9 21 1 20-10h64c-1 11 11 19 20 10 8-9 2-17-5-20 4-2 14-7 7-18-5-12-23-5-22 8z" fill="#fff" />
    </svg>
  );
}

export function Fish({ className }: Props) {
  return (
    <svg className={className} width="116" height="62" viewBox="0 0 116 62" aria-hidden="true">
      <path d="M6 31C22 4 60 2 84 25L110 8c-6 14-6 32 0 46L84 37C60 60 22 58 6 31z" fill="#2f7fb5" />
      <path d="M38 14c8 10 8 24 0 34M54 14c7 10 7 24 0 34" stroke="#8fd3f4" strokeWidth="4" fill="none" strokeLinecap="round" />
      <circle cx="24" cy="27" r="4" fill="#fff" />
    </svg>
  );
}
