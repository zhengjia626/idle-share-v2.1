from flask import request

from .errors import APIError


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise APIError(400, "Request body must be a JSON object")
    return data


def require_str(data, field):
    if field not in data:
        raise APIError(400, "Missing required field '%s'" % field)
    value = data[field]
    if not isinstance(value, str) or not value:
        raise APIError(400, "Field '%s' must be a non-empty string" % field)
    return value


def parse_int_arg(args, name, default, minimum=None, maximum=None):
    raw = args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise APIError(400, "Invalid value for '%s'" % name)
    if minimum is not None and value < minimum:
        raise APIError(400, "Invalid value for '%s'" % name)
    if maximum is not None and value > maximum:
        raise APIError(400, "Invalid value for '%s'" % name)
    return value


def row_to_dict(row):
    return {key: row[key] for key in row.keys()}
