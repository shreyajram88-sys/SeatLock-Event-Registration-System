"""Every API endpoint is rate limited, so the docs say so for each one."""


def add_throttled_response(result, generator, request, public):
    for path in result["paths"].values():
        for operation in path.values():
            operation["responses"]["429"] = {
                "description": "Too many requests (code throttled). See Retry-After.",
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                },
            }
    return result
