import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function WishlistEditor({ groupId }) {
  const [text, setText] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const g = await api.getGroup(groupId);
        const r = await api.getWishlist(groupId, g.me); // owners may always read their own list
        setText(r.items.join("\n"));
      } catch { /* empty list on first visit */ }
    })();
  }, [groupId]);

  async function save(e) {
    e.preventDefault();
    const items = text.split("\n").map((s) => s.trim()).filter(Boolean);
    try {
      await api.putWishlist(groupId, items);
      setMsg("Saved. Only your Secret Santa can read this.");
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <section className="panel">
      <h2>Your wishlist</h2>
      <form onSubmit={save} className="stack">
        <label>One idea per line, up to 20
          <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <button type="submit">Save wishlist</button>
      </form>
      {msg && <p className="muted">{msg}</p>}
    </section>
  );
}
