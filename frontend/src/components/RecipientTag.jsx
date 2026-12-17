import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function RecipientTag({ groupId }) {
  const [me, setMe] = useState(null);
  const [wishes, setWishes] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const m = await api.me(groupId);
        setMe(m);
        if (m.recipient) setWishes((await api.getWishlist(groupId, m.recipient.id)).items);
      } catch (e) {
        setError(e.message);
      }
    })();
  }, [groupId]);

  async function dismiss() {
    await api.ack(groupId);
    setMe({ ...me, changed: false });
  }

  if (error) return <p className="error">{error}</p>;
  if (!me?.recipient) return null;

  return (
    <section className="tag">
      <div className="tag-hole" aria-hidden="true" />
      <p className="muted">You are the Secret Santa for</p>
      <h2 className="tag-name">{me.recipient.name}</h2>
      <p>Keep it under <strong>{me.budget}</strong>.</p>
      {me.changed && (
        <p className="notice">
          Your recipient changed because someone left. Earlier gift ideas for a different person no longer apply.{" "}
          <button className="ghost" onClick={dismiss}>Got it</button>
        </p>
      )}
      <h3>Their wishlist</h3>
      {wishes.length === 0 ? <p className="muted">They have not added anything yet.</p> : (
        <ul>{wishes.map((w, i) => <li key={i}>{w}</li>)}</ul>
      )}
    </section>
  );
}
