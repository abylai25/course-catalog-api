"""print_schema.py — print the GraphQL SDL to stdout.

Run:  python print_schema.py
Useful for reviewing the schema without starting the server.
"""

from graphql_api import schema

print(schema.as_str())
