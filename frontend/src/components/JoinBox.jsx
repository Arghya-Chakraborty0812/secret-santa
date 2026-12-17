import { useState } from "react";
import { api } from "../api.js";

export default function JoinBox({ id, onJoined }) {
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    try {
      await api.join(id, name);
      onJoined();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="panel">
      <h1>You are invited</h1>
      <p className="muted">Enter the name your friends know you by to join this exchange.</p>
      <form onSubmit={submit} className="stack">
        <label>Your name
          <input required maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <button type="submit">Join group</button>
      </form>
      {error && <p className="error">{error}</p>}
    </section>
  );
}
