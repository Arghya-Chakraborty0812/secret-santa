import { fetchAuthSession } from "aws-amplify/auth";

const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

async function call(method, path, body) {
  const { tokens } = await fetchAuthSession();
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      // The JWT authorizer validates the ID token (its `aud` is the app client id).
      Authorization: tokens.idToken.toString(),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || res.statusText);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const api = {
  listGroups: () => call("GET", "/groups"),
  createGroup: (b) => call("POST", "/groups", b),
  getGroup: (id) => call("GET", `/groups/${id}`),
  join: (id, displayName) => call("POST", `/groups/${id}/join`, { displayName }),
  forbid: (id, a, b) => call("POST", `/groups/${id}/forbid`, { a, b }),
  unforbid: (id, a, b) => call("POST", `/groups/${id}/unforbid`, { a, b }),
  draw: (id) => call("POST", `/groups/${id}/draw`),
  me: (id) => call("GET", `/groups/${id}/me`),
  ack: (id) => call("POST", `/groups/${id}/me/ack`),
  putWishlist: (id, items) => call("PUT", `/groups/${id}/wishlist`, { items }),
  getWishlist: (id, owner) => call("GET", `/groups/${id}/wishlist/${owner}`),
  dropout: (id, memberId) => call("POST", `/groups/${id}/dropout`, memberId ? { memberId } : {}),
};
