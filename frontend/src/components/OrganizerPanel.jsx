import { useState } from "react";
import { api } from "../api.js";

export default function OrganizerPanel({ group, reload }) {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [error, setError] = useState("");
  const nameOf = (id) => group.members.find((m) => m.id === id)?.name ?? id;

  async function run(fn) {
    setError("");
    try {
      await fn();
      await reload();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <section className="panel">
      <h2>Organizer tools</h2>
      <h3>Who should not draw each other?</h3>
      <div className="row">
        <select value={a} onChange={(e) => setA(e.target.value)}>
          <option value="">Person</option>
          {group.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
        <select value={b} onChange={(e) => setB(e.target.value)}>
          <option value="">Person</option>
          {group.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
        <button disabled={!a || !b || a === b}
          onClick={() => run(async () => { await api.forbid(group.id, a, b); setA(""); setB(""); })}>
          Add restriction
        </button>
      </div>
      <ul className="plain">
        {(group.forbidden || []).map(([x, y]) => (
          <li key={x + y} className="row">
            <span>{nameOf(x)} and {nameOf(y)}</span>
            <button className="ghost" onClick={() => run(() => api.unforbid(group.id, x, y))}>Remove</button>
          </li>
        ))}
      </ul>
      <h3>Ready?</h3>
      <p className="muted">Nobody can join after the draw. You will not see who drew whom.</p>
      <button disabled={group.members.length < 3}
        onClick={() => window.confirm("Run the draw now?") && run(() => api.draw(group.id))}>
        Draw names
      </button>
      {error && <p className="error">{error}</p>}
    </section>
  );
}
