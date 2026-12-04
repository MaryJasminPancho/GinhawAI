-- One-time rename (Dec 2026): "Barangay Busay Hall" -> "Busay Barangay Hall", the way people
-- say it. The app recognizes both forms (app/halls.py), so this can run before or after the
-- backend update. Only names of exactly the form "Barangay <name> Hall" change; offices named
-- any other way (and staff edits) are left alone. Safe to re-run.
--   psql -U postgres -d ginhawai -f backend/db/migrate_barangay_hall_names_2026_12.sql
SET client_encoding = 'UTF8';

UPDATE lgu_offices
SET office_name = regexp_replace(office_name, '^Barangay (.+) Hall$', '\1 Barangay Hall')
WHERE office_name ~ '^Barangay (.+) Hall$'
  AND office_name !~* 'barangay hall$';

SELECT office_name FROM lgu_offices WHERE office_name ~* 'barangay hall$' ORDER BY office_name LIMIT 5;
