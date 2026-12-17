export default function Message({ error, success, children }) {
  if (error) return <div className="alert error" role="alert">{error}</div>;
  if (success) return <div className="alert success" role="status">{success}</div>;
  if (children) return <div className="alert">{children}</div>;
  return null;
}
