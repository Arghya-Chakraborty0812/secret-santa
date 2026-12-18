"""Single Lambda behind an API Gateway HTTP API. Routes are matched on routeKey."""
import json
import re
import secrets

from core import santa
from lib import db
from lib.http import HttpError, respond

MAX_MEMBERS = 30
MAX_FORBIDS = 50
MAX_WISHES = 20


# ---- small helpers -------------------------------------------------------------
def _sub(event):
    # Identity comes ONLY from the verified JWT, never from request parameters.
    return event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]


def _body(event):
    raw = event.get("body")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        raise HttpError(400, "Body must be valid JSON")
    if not isinstance(data, dict):
        raise HttpError(400, "Body must be a JSON object")
    return data


def _text(value, field, max_len):
    if not isinstance(value, str) or not value.strip():
        raise HttpError(400, f"{field} is required")
    value = value.strip()
    if len(value) > max_len:
        raise HttpError(400, f"{field} must be at most {max_len} characters")
    return value


def _gid(event):
    return event["pathParameters"]["id"]


def _meta(gid):
    meta = db.get_item(db.gpk(gid), "META")
    if not meta:
        raise HttpError(404, "Group not found")
    return meta


def _member(gid, sub):
    m = db.get_item(db.gpk(gid), f"MEMBER#{sub}")
    if not m:
        raise HttpError(403, "You are not a member of this group")
    return m


def _require_organizer(meta, sub):
    if meta["organizerId"] != sub:
        raise HttpError(403, "Only the organizer can do this")


# ---- handlers ------------------------------------------------------------------
def create_group(event):
    sub, b = _sub(event), _body(event)
    name = _text(b.get("name"), "name", 60)
    display = _text(b.get("displayName"), "displayName", 40)
    budget = b.get("budget")
    if not isinstance(budget, int) or isinstance(budget, bool) or not 1 <= budget <= 1_000_000:
        raise HttpError(400, "budget must be a positive whole number")
    gid = secrets.token_urlsafe(6)  # doubles as the invite code
    pk = db.gpk(gid)
    db.transact([
        db.t_put({"PK": pk, "SK": "META", "name": name, "budget": budget, "status": "OPEN",
                  "version": 0, "organizerId": sub}, cond="attribute_not_exists(PK)"),
        db.t_put({"PK": pk, "SK": f"MEMBER#{sub}", "name": display}),
        db.t_put({"PK": f"USER#{sub}", "SK": pk, "groupId": gid, "name": name}),
    ])
    return respond({"id": gid}, 201)


def list_groups(event):
    items = db.query_pk(f"USER#{_sub(event)}")
    return respond({"groups": [{"id": i["groupId"], "name": i["name"]} for i in items]})


def get_group(event):
    gid, sub = _gid(event), _sub(event)
    _member(gid, sub)
    g = db.load_group(gid)
    meta = g["meta"]
    out = {
        "id": gid, "name": meta["name"], "budget": meta["budget"], "status": meta["status"],
        "organizerId": meta["organizerId"], "me": sub,
        "members": sorted(({"id": k, "name": v["name"]} for k, v in g["members"].items()),
                          key=lambda m: m["name"].lower()),
    }
    if meta["organizerId"] == sub:  # who is off-limits with whom stays private
        out["forbidden"] = sorted([list(p) for p in g["forbids"]])
    return respond(out)


def join_group(event):
    gid, sub = _gid(event), _sub(event)
    display = _text(_body(event).get("displayName"), "displayName", 40)
    g = db.load_group(gid)
    meta = g["meta"]
    if not meta:
        raise HttpError(404, "Group not found")
    if meta["status"] != "OPEN":
        raise HttpError(409, "The draw has already happened; this group is closed")
    if sub in g["members"]:
        raise HttpError(409, "You already joined this group")
    if len(g["members"]) >= MAX_MEMBERS:
        raise HttpError(409, f"Groups are limited to {MAX_MEMBERS} people")
    pk = db.gpk(gid)
    db.transact([
        db.t_check(pk, "META", "#s = :o", {"#s": "status"}, {":o": "OPEN"}),
        db.t_put({"PK": pk, "SK": f"MEMBER#{sub}", "name": display},
                 cond="attribute_not_exists(PK)"),
        db.t_put({"PK": f"USER#{sub}", "SK": pk, "groupId": gid, "name": meta["name"]}),
    ])
    return respond({"joined": gid}, 201)


def _pair(a, b):
    return sorted([a, b])


def forbid(event):
    gid, sub, b = _gid(event), _sub(event), _body(event)
    meta = _meta(gid)
    _require_organizer(meta, sub)
    if meta["status"] != "OPEN":
        raise HttpError(409, "Restrictions can only be changed before the draw")
    a, c = b.get("a"), b.get("b")
    if not isinstance(a, str) or not isinstance(c, str) or a == c:
        raise HttpError(400, "Pick two different people")
    g = db.load_group(gid)
    if a not in g["members"] or c not in g["members"]:
        raise HttpError(400, "Both people must be members")
    if len(g["forbids"]) >= MAX_FORBIDS:
        raise HttpError(409, f"At most {MAX_FORBIDS} restrictions per group")
    x, y = _pair(a, c)
    db.table().put_item(Item={"PK": db.gpk(gid), "SK": f"FORBID#{x}#{y}", "a": x, "b": y})
    return respond({"forbidden": [x, y]}, 201)


def unforbid(event):
    gid, sub, b = _gid(event), _sub(event), _body(event)
    meta = _meta(gid)
    _require_organizer(meta, sub)
    if meta["status"] != "OPEN":
        raise HttpError(409, "Restrictions can only be changed before the draw")
    x, y = _pair(str(b.get("a")), str(b.get("b")))
    db.table().delete_item(Key={"PK": db.gpk(gid), "SK": f"FORBID#{x}#{y}"})
    return respond({"removed": [x, y]})


def run_draw(event):
    gid, sub = _gid(event), _sub(event)
    g = db.load_group(gid)
    meta = g["meta"]
    if not meta:
        raise HttpError(404, "Group not found")
    _require_organizer(meta, sub)
    if meta["status"] != "OPEN":
        raise HttpError(409, "The draw has already happened")
    members = list(g["members"])
    if len(members) < 3:
        raise HttpError(422, "You need at least 3 people to draw")
    result = santa.draw(members, santa.expand_forbidden(g["forbids"]))
    if result is None:
        raise HttpError(422, "No valid draw exists with these restrictions. "
                             "Remove a restriction or invite more people.")
    pk = db.gpk(gid)
    ops = [db.t_update(pk, "META", "SET #s = :d ADD version :one", "#s = :o",
                       {"#s": "status"}, {":d": "DRAWN", ":o": "OPEN", ":one": 1})]
    ops += [db.t_put({"PK": pk, "SK": f"ASSIGN#{giver}", "receiver": r, "changed": False})
            for giver, r in result.items()]
    db.transact(ops)
    return respond({"status": "DRAWN"})


def get_me(event):
    gid, sub = _gid(event), _sub(event)
    meta = _meta(gid)
    _member(gid, sub)
    if meta["status"] != "DRAWN":
        return respond({"status": meta["status"]})
    pk = db.gpk(gid)
    a = db.get_item(pk, f"ASSIGN#{sub}")
    if not a:
        raise HttpError(404, "No assignment found")
    recv = db.get_item(pk, f"MEMBER#{a['receiver']}")
    return respond({
        "status": "DRAWN", "budget": meta["budget"],
        "recipient": {"id": a["receiver"], "name": recv["name"] if recv else "?"},
        "changed": bool(a.get("changed")),
    })


def ack_change(event):
    gid, sub = _gid(event), _sub(event)
    _member(gid, sub)
    if db.get_item(db.gpk(gid), f"ASSIGN#{sub}"):
        db.table().update_item(Key={"PK": db.gpk(gid), "SK": f"ASSIGN#{sub}"},
                               UpdateExpression="SET changed = :f",
                               ExpressionAttributeValues={":f": False})
    return respond({"ok": True})


def put_wishlist(event):
    gid, sub, b = _gid(event), _sub(event), _body(event)
    _meta(gid)
    _member(gid, sub)
    items = b.get("items")
    if not isinstance(items, list) or len(items) > MAX_WISHES:
        raise HttpError(400, f"items must be a list of at most {MAX_WISHES} entries")
    clean = [_text(i, "wishlist item", 200) for i in items if isinstance(i, str) and i.strip()]
    db.table().put_item(Item={"PK": db.gpk(gid), "SK": f"WISH#{sub}", "items": clean})
    return respond({"items": clean})


def get_wishlist(event):
    gid, sub = _gid(event), _sub(event)
    owner = event["pathParameters"]["ownerId"]
    meta = _meta(gid)
    _member(gid, sub)
    if owner != sub:  # only your own list, or the list of the person you drew
        a = db.get_item(db.gpk(gid), f"ASSIGN#{sub}") if meta["status"] == "DRAWN" else None
        if not a or a["receiver"] != owner:
            raise HttpError(403, "You can only read the wishlist of the person you drew")
    item = db.get_item(db.gpk(gid), f"WISH#{owner}")
    return respond({"items": item["items"] if item else []})


def dropout(event):
    gid, sub, b = _gid(event), _sub(event), _body(event)
    target = b.get("memberId") or sub
    g = db.load_group(gid)
    meta = g["meta"]
    if not meta:
        raise HttpError(404, "Group not found")
    if sub not in g["members"]:
        raise HttpError(403, "You are not a member of this group")
    if target != sub:
        _require_organizer(meta, sub)
    if target not in g["members"]:
        raise HttpError(404, "That person is not in the group")
    if target == meta["organizerId"]:
        raise HttpError(400, "The organizer can't leave their own group")

    pk = db.gpk(gid)
    ops = [db.t_delete(pk, f"MEMBER#{target}"), db.t_delete(f"USER#{target}", pk),
           db.t_delete(pk, f"WISH#{target}")]
    ops += [db.t_delete(pk, f"FORBID#{a}#{c}") for a, c in g["forbids"] if target in (a, c)]
    remaining = [m for m in g["members"] if m != target]

    if meta["status"] == "OPEN":
        ops.insert(0, db.t_check(pk, "META", "#s = :o", {"#s": "status"}, {":o": "OPEN"}))
        db.transact(ops)
        return respond({"removed": target, "mode": "before-draw", "notified": []})

    if len(remaining) < 3:
        raise HttpError(409, "Fewer than 3 people would remain; cancel the group instead")
    assign = {giver: v["receiver"] for giver, v in g["assign"].items()}
    forbidden = santa.expand_forbidden(g["forbids"])

    repaired = santa.repair(assign, target, forbidden)
    if repaired:
        new, changed = repaired
        mode = "repair"
    else:  # last resort: everyone gets a fresh draw
        new = santa.draw(remaining, forbidden)
        if new is None:
            raise HttpError(409, "No valid draw exists without this person; "
                                 "remove a restriction or cancel the group")
        changed, mode = set(remaining), "redraw"

    ops.append(db.t_delete(pk, f"ASSIGN#{target}"))
    ops.append(db.t_update(pk, "META", "ADD version :one", "version = :v AND #s = :d",
                           {"#s": "status"},
                           {":one": 1, ":v": meta["version"], ":d": "DRAWN"}))
    ops += [db.t_put({"PK": pk, "SK": f"ASSIGN#{giver}", "receiver": new[giver], "changed": True})
            for giver in changed]
    db.transact(ops)
    return respond({"removed": target, "mode": mode, "notified": len(changed)})


ROUTES = {
    "POST /groups": create_group,
    "GET /groups": list_groups,
    "GET /groups/{id}": get_group,
    "POST /groups/{id}/join": join_group,
    "POST /groups/{id}/forbid": forbid,
    "POST /groups/{id}/unforbid": unforbid,
    "POST /groups/{id}/draw": run_draw,
    "GET /groups/{id}/me": get_me,
    "POST /groups/{id}/me/ack": ack_change,
    "PUT /groups/{id}/wishlist": put_wishlist,
    "GET /groups/{id}/wishlist/{ownerId}": get_wishlist,
    "POST /groups/{id}/dropout": dropout,
}


_COMPILED = []
for _key, _fn in ROUTES.items():
    _method, _path = _key.split(" ", 1)
    _COMPILED.append((_method, re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", _path) + "/?$"), _fn))


def _resolve(event):
    """Works with 12 explicit routes (routeKey) or one catch-all route (ANY /{proxy+})."""
    fn = ROUTES.get(event.get("routeKey"))
    if fn:
        return fn
    method = event.get("requestContext", {}).get("http", {}).get("method")
    path = event.get("rawPath", "")
    for m, rx, fn in _COMPILED:
        match = rx.match(path) if m == method else None
        if match:
            event["pathParameters"] = match.groupdict()
            return fn
    return None


def handler(event, context=None):
    fn = _resolve(event)
    if not fn:
        return respond({"error": "Not found"}, 404)
    try:
        return fn(event)
    except HttpError as e:
        return respond({"error": e.message}, e.status)
    except Exception:  # never leak internals
        import traceback
        traceback.print_exc()
        return respond({"error": "Internal error"}, 500)
