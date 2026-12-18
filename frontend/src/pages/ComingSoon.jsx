export default function ComingSoon({ title, note }) {
  return (
    <>
      <h1>{title}</h1>
      <div className="card" style={{ textAlign: "center", padding: "48px 24px" }}>
        <div style={{ fontSize: 40, marginBottom: 8 }}>🚧</div>
        <h2 style={{ margin: "0 0 6px" }}>Coming soon</h2>
        <p className="muted" style={{ margin: 0 }}>
          {note || "This section will be available in the next phase."}
        </p>
      </div>
    </>
  );
}
