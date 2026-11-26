import jwt

from security import create_access_token

token = create_access_token(1)
print(f"valid token: {token[:32]}...")
print("9 token probes:")

probes = [
    ("valid", token),
    ("changed last char", token[:-1] + ("A" if token[-1] != "A" else "B")),
    ("empty", ""),
    ("bearer text", "Bearer " + token),
    ("alg none", "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.e30."),
]
valid_parts = token.split(".")
probes.extend([
    ("bad payload", valid_parts[0] + ".e30." + valid_parts[2]),
    ("bad signature", valid_parts[0] + "." + valid_parts[1] + ".bad"),
    ("no signature", valid_parts[0] + "." + valid_parts[1] + "."),
    ("random compact", "aaaa.bbbb.cccc"),
])
for label, candidate in probes:
    try:
        jwt.decode(candidate, options={"verify_signature": False})
        print(f"ok  {label}")
    except jwt.InvalidTokenError as exc:
        print(f"FAIL {label}: {exc}")
