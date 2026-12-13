"""
Validate immutable project records independently of the application.

Use the models module for projects, claims, passages, objections and
complete histories. Importing these records requires only Pydantic and
the Python standard library.

Notes
-----
A history validates identities and links within the supplied records.
Readers still need to assess whether the evidence supports the claim.
"""
