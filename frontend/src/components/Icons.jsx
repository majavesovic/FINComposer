// Jednostavne SVG ikonice (bez spoljnih biblioteka).
const make = (d, viewBox = "0 0 24 24") => function Icon({ size = 20, ...rest }) {
  return (
    <svg viewBox={viewBox} width={size} height={size} fill="currentColor" aria-hidden="true" {...rest}>
      <path d={d} />
    </svg>
  );
};

export const HomeIcon = make("M12 3 2 11h3v10h6v-6h2v6h6V11h3L12 3z");
export const SearchIcon = make("M10.5 3a7.5 7.5 0 0 1 5.9 12.1l4.8 4.8-1.4 1.4-4.8-4.8A7.5 7.5 0 1 1 10.5 3zm0 2a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11z");
export const LibraryIcon = make("M4 3h2v18H4V3zm4 0h2v18H8V3zm4.3 1.2 1.9-.7 6.5 17.3-1.9.7-6.5-17.3z");
export const SparkIcon = make("M12 2l2.2 6.3L20.5 10l-6.3 2.2L12 18.5l-2.2-6.3L3.5 10l6.3-1.7L12 2zm7 13 1 2.6 2.6 1-2.6 1L19 22.2l-1-2.6-2.6-1 2.6-1L19 15z");
export const SmileIcon = make("M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm0 2a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM8.5 9a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zm7 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3zM7.8 14h8.4a4.6 4.6 0 0 1-8.4 0z");
export const ClockIcon = make("M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm0 2a8 8 0 1 0 0 16 8 8 0 0 0 0-16zm1 3v4.6l3.5 2.1-1 1.7L11 12.7V7h2z");
export const UserIcon = make("M12 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm0 12c5 0 9 2.5 9 5.5V22H3v-2.5C3 16.5 7 14 12 14z");
export const DatabaseIcon = make("M12 2c4.4 0 8 1.6 8 3.5v13c0 1.9-3.6 3.5-8 3.5s-8-1.6-8-3.5v-13C4 3.6 7.6 2 12 2zm6 6.3C16.5 9.3 14.4 9.8 12 9.8s-4.5-.5-6-1.5V12c0 .6 2.3 1.8 6 1.8s6-1.2 6-1.8V8.3zm0 6.6c-1.5 1-3.6 1.4-6 1.4s-4.5-.5-6-1.4v3.6c0 .6 2.3 1.5 6 1.5s6-.9 6-1.5v-3.6zM12 4C8.3 4 6 5 6 5.5S8.3 7 12 7s6-1 6-1.5S15.7 4 12 4z");
export const PlayIcon = make("M8 5.1v13.8a.8.8 0 0 0 1.2.7l10.6-6.9a.8.8 0 0 0 0-1.4L9.2 4.4A.8.8 0 0 0 8 5.1z");
export const PauseIcon = make("M6 4h4v16H6V4zm8 0h4v16h-4V4z");
export const NextIcon = make("M5 5.3v13.4a.6.6 0 0 0 1 .5l9-6.7a.6.6 0 0 0 0-1L6 4.8a.6.6 0 0 0-1 .5zM16 4h2.5v16H16V4z");
export const PrevIcon = make("M19 5.3v13.4a.6.6 0 0 1-1 .5l-9-6.7a.6.6 0 0 1 0-1l9-6.7a.6.6 0 0 1 1 .5zM5.5 4H8v16H5.5V4z");
export const VolumeIcon = make("M3 9h4l5-4v14l-5-4H3V9zm13.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z");
export const PlusIcon = make("M11 4h2v7h7v2h-7v7h-2v-7H4v-2h7V4z");
