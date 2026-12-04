"""Recognizing a barangay hall by its office name.

A barangay hall only serves its own residents, so the app lists it only for its own barangay
and names it in the "get your barangay certificate at ..." notes. Halls are named the way people
say them ("Busay Barangay Hall"); older names that start with "Barangay" / "Brgy." still count.
"""
import re

HALL_RE = re.compile(r"^(barangay|brgy\.?)\s|\bbarangay hall$", re.I)
# The same test for PostgreSQL (~*), e.g. "WHERE o.office_name ~* " + HALL_SQL
HALL_SQL = r"'^(barangay|brgy\.?)\s|\mbarangay hall$'"


def is_barangay_hall(office_name: str | None) -> bool:
    return bool(office_name and HALL_RE.search(office_name.strip()))
