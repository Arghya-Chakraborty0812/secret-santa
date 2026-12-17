import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import JoinBox from "../components/JoinBox.jsx";
import RecipientTag from "../components/RecipientTag.jsx";
import WishlistEditor from "../components/WishlistEditor.jsx";
import OrganizerPanel from "../components/OrganizerPanel.jsx";

export default function Group() {
  const { id } = useParams();
  const nav = useNavigate();
  const [group, setGroup] = useState(null);
  const [notMember, setNotMember] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setGroup(await api.getGroup(id));
      setNotMember(false);
    } catch (e) {
      if (e.status === 403) setNotMember(true);
      else setError(e.message);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  if (error) return <p className="error">{error}</p>;
  if (notMember) return <JoinBox id={id} onJoined={load} />;
  if (!group) return <p className="muted">Loading…</p>;

  const isOrganizer = group.organizerId === group.me;
  const drawn = group.status === "DRAWN";
  const inviteUrl = `${window.location.origin}/g/${id}`;

  async function leave(memberId) {
    const who = memberId ? "remove this person" : "leave this group";
    if (!window.confirm(`Are you sure you want to ${who}?`)) return;
    try {
      await api.dropout(id, memberId);
      if (!memberId) nav("/");
      else load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="stack">
      <section className="panel">
        <h1>{group.name}</h1>
        <p className="muted">Budget per gift: <strong>{group.budget}</strong> · {group.members.length} people · {drawn ? "Names drawn" : "Waiting for the draw"}</p>
        {!drawn && (
          <p>
            Invite link: <code>{inviteUrl}</code>{" "}
            <button className="ghost" onClick={() => navigator.clipboard.writeText(inviteUrl)}>Copy</button>
          </p>
        )}
      </section>

      {drawn && <RecipientTag groupId={id} />}

      <WishlistEditor groupId={id} />

      {isOrganizer && !drawn && <OrganizerPanel group={group} reload={load} />}

      <section className="panel">
        <h2>People</h2>
        <ul className="plain">
          {group.members.map((m) => (
            <li key={m.id} className="row">
              <span>{m.name}{m.id === group.organizerId ? " (organizer)" : ""}{m.id === group.me ? " (you)" : ""}</span>
              {isOrganizer && m.id !== group.me && (
                <button className="ghost danger" onClick={() => leave(m.id)}>Remove</button>
              )}
            </li>
          ))}
        </ul>
        {!isOrganizer && <button className="ghost danger" onClick={() => leave(null)}>Leave group</button>}
      </section>
    </div>
  );
}
