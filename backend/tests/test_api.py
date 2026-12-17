"""End-to-end API test against moto's fake DynamoDB (no AWS account needed)."""
import json
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.update(TABLE_NAME="santa-test", AWS_DEFAULT_REGION="us-east-1",
                  AWS_ACCESS_KEY_ID="x", AWS_SECRET_ACCESS_KEY="x")

from core import santa  # noqa: E402


@pytest.fixture()
def api():
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="santa-test", BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "PK", "AttributeType": "S"},
                                  {"AttributeName": "SK", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"},
                       {"AttributeName": "SK", "KeyType": "RANGE"}])
        from lib import db
        db.reset()
        import api as api_module
        yield api_module


def call(api, route, sub, body=None, params=None):
    event = {"routeKey": route, "pathParameters": params or {},
             "body": json.dumps(body) if body is not None else None,
             "requestContext": {"authorizer": {"jwt": {"claims": {"sub": sub}}}}}
    r = api.handler(event)
    return r["statusCode"], json.loads(r["body"])


def setup_group(api, names):
    s, b = call(api, "POST /groups", names[0],
                {"name": "Xmas", "budget": 1000, "displayName": names[0]})
    assert s == 201
    gid = b["id"]
    for n in names[1:]:
        s, _ = call(api, "POST /groups/{id}/join", n, {"displayName": n}, {"id": gid})
        assert s == 201
    return gid


def everyone_sees(api, gid, names):
    out = {}
    for n in names:
        s, b = call(api, "GET /groups/{id}/me", n, params={"id": gid})
        assert s == 200
        out[n] = b["recipient"]["id"]
    return out


def test_full_flow_with_dropout(api):
    names = ["asha", "bilal", "chen", "divya", "emeka", "farah"]
    gid = setup_group(api, names)
    p = {"id": gid}

    assert call(api, "POST /groups/{id}/forbid", "asha", {"a": "asha", "b": "bilal"}, p)[0] == 201
    assert call(api, "POST /groups/{id}/forbid", "bilal", {"a": "chen", "b": "divya"}, p)[0] == 403
    assert call(api, "POST /groups/{id}/draw", "bilal", None, p)[0] == 403
    assert call(api, "POST /groups/{id}/draw", "asha", None, p)[0] == 200
    assert call(api, "POST /groups/{id}/draw", "asha", None, p)[0] == 409  # no double draw

    forb = santa.expand_forbidden([("asha", "bilal")])
    before = everyone_sees(api, gid, names)
    assert santa.is_valid(before, names, forb)

    # wishlists: only the owner and their Santa may read
    call(api, "PUT /groups/{id}/wishlist", "bilal", {"items": ["socks", "tea"]}, p)
    santa_of_bilal = next(g for g, r in before.items() if r == "bilal")
    stranger = next(n for n in names if n not in (santa_of_bilal, "bilal"))
    wp = {"id": gid, "ownerId": "bilal"}
    assert call(api, "GET /groups/{id}/wishlist/{ownerId}", santa_of_bilal, None, wp)[1]["items"] == ["socks", "tea"]
    assert call(api, "GET /groups/{id}/wishlist/{ownerId}", stranger, None, wp)[0] == 403
    assert call(api, "GET /groups/{id}/wishlist/{ownerId}", "bilal", None, wp)[0] == 200

    # the group endpoint must never leak assignments
    s, grp = call(api, "GET /groups/{id}", "chen", None, p)
    assert s == 200 and "assign" not in json.dumps(grp).lower() and "forbidden" not in grp

    # dropout: only a few people change, result stays valid
    s, res = call(api, "POST /groups/{id}/dropout", "divya", {}, p)
    assert s == 200, res
    remaining = [n for n in names if n != "divya"]
    after = {}
    flagged = set()
    for n in remaining:
        s, b = call(api, "GET /groups/{id}/me", n, None, p)
        after[n] = b["recipient"]["id"]
        if b["changed"]:
            flagged.add(n)
    assert santa.is_valid(after, remaining, forb)
    assert flagged == {n for n in remaining if after[n] != before[n]}
    call(api, "POST /groups/{id}/me/ack", next(iter(flagged)), None, p)
    # removed member lost access
    assert call(api, "GET /groups/{id}/me", "divya", None, p)[0] == 403


def test_infeasible_draw_is_reported(api):
    gid = setup_group(api, ["a", "b", "c"])
    call(api, "POST /groups/{id}/forbid", "a", {"a": "a", "b": "b"}, {"id": gid})
    s, b = call(api, "POST /groups/{id}/draw", "a", None, {"id": gid})
    assert s == 422 and "No valid draw" in b["error"]


def test_cannot_join_after_draw(api):
    gid = setup_group(api, ["a", "b", "c", "d"])
    call(api, "POST /groups/{id}/draw", "a", None, {"id": gid})
    s, _ = call(api, "POST /groups/{id}/join", "late", {"displayName": "late"}, {"id": gid})
    assert s == 409
