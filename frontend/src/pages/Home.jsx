import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";

export default function Home() {
  const nav = useNavigate();
  const [groups, setGroups] = useState(null);
  const [form, setForm] = useState({ name: "", budget: 1000, displayName: "" });
  const [error, setError] = useState("");

  useEffect(() => {
    api.listGroups().then((r) => setGroups(r.groups)).catch((e) => setError(e.message));
  }, []);

  async function create(e) {
    e.preventDefault();
    setError("");
    try {
      const { id } = await api.createGroup({ ...form, budget: Number(form.budget) });
      nav(`/g/${id}`);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="stack">
      <section className="panel">
        <h2>Your exchanges</h2>
        {groups === null && <p className="muted">Loading…</p>}
        {groups?.length === 0 && <p className="muted">You are not in any exchange yet. Start one below, or open an invite link from a friend.</p>}
        <ul className="plain">
          {groups?.map((g) => (
            <li key={g.id}><Link to={`/g/${g.id}`}>{g.name}</Link></li>
          ))}
        </ul>
      </section>

      <section className="panel">
        <h2>Start an exchange</h2>
        <form onSubmit={create} className="stack">
          <label>Group name
            <input required maxLength={60} value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
          <label>Budget per gift (whole number)
            <input required type="number" min="1" value={form.budget}
              onChange={(e) => setForm({ ...form, budget: e.target.value })} />
          </label>
          <label>Your name, as friends will see it
            <input required maxLength={40} value={form.displayName}
              onChange={(e) => setForm({ ...form, displayName: e.target.value })} />
          </label>
          <button type="submit">Create group</button>
        </form>
        {error && <p className="error">{error}</p>}
      </section>
    </div>
  );
}
