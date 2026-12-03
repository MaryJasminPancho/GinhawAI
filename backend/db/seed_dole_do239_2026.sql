-- TUPAD details checked against DOLE Department Order No. 239, s. 2023 (copy given to the team
-- by DOLE, Nov 2026). Run after schema_admin.sql (which allows the 'senior' condition). Safe to re-run.
SET client_encoding = 'UTF8';

-- Certification of Fit to Work: DO 239-23 Sec. 11 names senior citizens; the DOLE Region VII
-- Regional Director (validation form, Dec 2026) added pregnant women and PWDs. The chat asks
-- about the household, not the person joining, so show it for every TUPAD result (optional)
-- and say in the note who needs it.
UPDATE document_requirements d SET
    for_crisis = NULL,
    is_mandatory = FALSE,
    notes = 'Only if the person joining is 60 or older, pregnant, or a person with disability. From the local health unit or a private health office. Seniors may join TUPAD if fit to work and not doing hazardous work. [DOLE DO 239-23 Sec. 8, 11; DOLE Region VII]'
FROM programs p
WHERE d.program_id = p.program_id
  AND p.program_name = 'Tulong Panghanapbuhay sa Ating Disadvantaged/Displaced Workers (TUPAD)'
  AND d.document_name = 'Certification of Fit to Work';

-- Sec. 10(a), 11(b), Annex D: the Profile of TUPAD Beneficiaries is filled out during profiling by
-- DOLE and its partner (LGU or barangay), not prepared by the citizen (DOLE Region VII validation
-- form, Dec 2026: "Accomplished Beneficiary Profile upon profiling conducted by DOLE in the brgy/LGU").
UPDATE document_requirements d SET
    document_name = 'Accomplished Beneficiary Profile',
    notes = 'You don''t prepare this: DOLE and its partner (your LGU or barangay) fill it out with you during profiling. [DOLE DO 239-23 Sec. 10(a), Annex D; DOLE Region VII]'
FROM programs p
WHERE d.program_id = p.program_id
  AND p.program_name = 'Tulong Panghanapbuhay sa Ating Disadvantaged/Displaced Workers (TUPAD)'
  AND d.document_name IN ('Accomplished TUPAD Application Form', 'Accomplished Beneficiary Profile');

-- Sec. 5c, 8: TUPAD is for the person who will do the work. The chat's work question is about the
-- household's main earner, so it can't decide TUPAD (a jobless member of a household whose main
-- earner has a regular job would be wrongly turned away). The applicant's own work is checked at
-- the office instead; the app shows it as "checked at the office" with a note.
UPDATE eligibility_criteria c SET
    attribute = 'is_disadvantaged_worker',
    operator = '=',
    threshold_value = 'true'
FROM programs p
WHERE c.program_id = p.program_id
  AND p.program_name = 'Tulong Panghanapbuhay sa Ating Disadvantaged/Displaced Workers (TUPAD)'
  AND c.attribute = 'employment_status';

-- Where Cebu City residents register for TUPAD: the DOLE Tri-City Field Office (Cebu City, Mandaue
-- and Lapu-Lapu); the Provincial Field Office covers the province's districts. Address, hours and
-- phone from the DOLE Region VII validation form (Dec 2026); DO 239-23 Sec. 12(a) says to apply at
-- the nearest DOLE Regional/Provincial/Field Office. The name must match PROGRAM_OFFICE in
-- app/action_plan.py. An old "DOLE Cebu Provincial Field Office" row (dev data) is renamed.
UPDATE lgu_offices SET
    office_name = 'DOLE Tri-City Field Office (Region VII)',
    address = '3rd & 4th Floor, DOLE VII Building, corner Gorordo Ave. and Gen. Maxilom Ave., Cebu City',
    barangay_code = NULL,
    contact_number = '(032) 266-2792',
    operating_hours = 'Mon–Fri, 8:00 AM – 5:00 PM'
WHERE office_name = 'DOLE Cebu Provincial Field Office'
  AND NOT EXISTS (SELECT 1 FROM lgu_offices WHERE office_name = 'DOLE Tri-City Field Office (Region VII)');

INSERT INTO lgu_offices (office_name, address, barangay_code, contact_number, operating_hours)
SELECT 'DOLE Tri-City Field Office (Region VII)',
       '3rd & 4th Floor, DOLE VII Building, corner Gorordo Ave. and Gen. Maxilom Ave., Cebu City',
       NULL, '(032) 266-2792', 'Mon–Fri, 8:00 AM – 5:00 PM'
WHERE NOT EXISTS (SELECT 1 FROM lgu_offices WHERE office_name = 'DOLE Tri-City Field Office (Region VII)');
