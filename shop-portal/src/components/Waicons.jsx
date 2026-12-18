// Line icons for the Messages screens. Self-contained (drawn with currentColor) so they stay white inside the green
// chat header and readable in dark mode - the portal's colourful <Icon> set has no chat / send / tick icons.

const paths = {
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 3.6-6 8-6s8 2 8 6" /></>,
  file: <><path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z" /><path d="M14 3v5h5" /></>,
  template: <><rect x="4" y="3" width="16" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h5" /></>,
  chat: <path d="M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-8l-5 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z" />,
  inbox: <><path d="M3 13l3-8h12l3 8v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" /><path d="M3 13h5l1 3h6l1-3h5" /></>,
  reply: <><path d="M9 7 4 12l5 5" /><path d="M4 12h10a6 6 0 0 1 6 6v1" /></>,
  send: <><path d="M21 3 10 14" /><path d="M21 3l-7 18-4-7-7-4z" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></>,
  down: <path d="m6 9 6 6 6-6" />,
  back: <path d="M19 12H5M11 6l-6 6 6 6" />,
  refresh: <><path d="M20 11a8 8 0 0 0-14.5-3.5L4 9" /><path d="M4 4v5h5" /><path d="M4 13a8 8 0 0 0 14.5 3.5L20 15" /><path d="M20 20v-5h-5" /></>,
  eye: <><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  alert: <><path d="M12 3 2 20h20z" /><path d="M12 10v4M12 17v.01" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  close: <path d="M6 6l12 12M18 6 6 18" />,
  tick: <><path d="m2 12.5 4 4L14 8" /><path d="m10 15.5 1 1L20 8" /></>, // double tick (message sent)
};

export default function WaIcon({ name, size = 20, className = "" }) {
  return (
    <svg className={`wx-ico ${className}`.trim()} width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name] || paths.chat}
    </svg>
  );
}

// WhatsApp "sent" double tick, shown on our own messages
export function Tick({ size = 15 }) {
  return <span className="wx-tick" aria-hidden="true" style={{ display: "inline-flex", verticalAlign: "middle" }}><WaIcon name="tick" size={size} /></span>;
}
