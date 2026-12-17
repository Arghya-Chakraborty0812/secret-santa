"""Thin DynamoDB helpers. Single table: PK/SK (see README for the item layout)."""
import os

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from lib.http import HttpError

_resource = None


def reset():  # used by tests
    global _resource
    _resource = None


def _ddb():
    global _resource
    if _resource is None:
        _resource = boto3.resource("dynamodb")
    return _resource


def table():
    return _ddb().Table(os.environ["TABLE_NAME"])


def gpk(gid: str) -> str:
    return f"GROUP#{gid}"


def get_item(pk: str, sk: str):
    return table().get_item(Key={"PK": pk, "SK": sk}).get("Item")


def query_pk(pk: str):
    items, kwargs = [], {"KeyConditionExpression": Key("PK").eq(pk)}
    while True:
        resp = table().query(**kwargs)
        items.extend(resp["Items"])
        if "LastEvaluatedKey" not in resp:
            return items
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def load_group(gid: str):
    """Everything stored under GROUP#gid, split by item type."""
    g = {"meta": None, "members": {}, "forbids": set(), "assign": {}, "wishes": {}}
    for it in query_pk(gpk(gid)):
        sk = it["SK"]
        if sk == "META":
            g["meta"] = it
        elif sk.startswith("MEMBER#"):
            g["members"][sk[7:]] = it
        elif sk.startswith("FORBID#"):
            g["forbids"].add((it["a"], it["b"]))
        elif sk.startswith("ASSIGN#"):
            g["assign"][sk[7:]] = it
        elif sk.startswith("WISH#"):
            g["wishes"][sk[5:]] = it
    return g


# ---- transaction op builders -------------------------------------------------
def _op(kind, table_name, **kw):
    return {kind: {"TableName": table_name, **{k: v for k, v in kw.items() if v}}}


def t_put(item, cond=None, names=None, values=None):
    return _op("Put", os.environ["TABLE_NAME"], Item=item, ConditionExpression=cond,
               ExpressionAttributeNames=names, ExpressionAttributeValues=values)


def t_delete(pk, sk):
    return _op("Delete", os.environ["TABLE_NAME"], Key={"PK": pk, "SK": sk})


def t_update(pk, sk, expr, cond=None, names=None, values=None):
    return _op("Update", os.environ["TABLE_NAME"], Key={"PK": pk, "SK": sk},
               UpdateExpression=expr, ConditionExpression=cond,
               ExpressionAttributeNames=names, ExpressionAttributeValues=values)


def t_check(pk, sk, cond, names=None, values=None):
    return _op("ConditionCheck", os.environ["TABLE_NAME"], Key={"PK": pk, "SK": sk},
               ConditionExpression=cond, ExpressionAttributeNames=names,
               ExpressionAttributeValues=values)


def transact(ops):
    try:
        _ddb().meta.client.transact_write_items(TransactItems=ops)
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            raise HttpError(409, "The group changed while you were acting. Reload and try again.")
        raise
