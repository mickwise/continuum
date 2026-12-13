"""
Store one project in a SQLite file using SQLAlchemy Core.

The engine module owns connection lifetimes. Repository functions borrow
one transaction and use the tables and migrations declared in schema.
"""
