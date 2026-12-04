"""After the result (2nd consultation: "That's all?"): a step-by-step Action Plan and urgent
help contacts.

For every program the household can or may apply for: get the documents ready (with where and
how to get each missing one), where to go, what happens there, and upcoming schedules. When the
citizen reported a crisis, urgent contacts come first.

Fees and places below are general guidance for Cebu City; each says to confirm at the office.
VERIFY with the CSWDO before the defense.
"""

import re

from app.halls import is_barangay_hall
from app.textfmt import one_per_line

L = ("en", "fil", "ceb")


def _t(d: dict, lang: str) -> str:
    return d.get(lang) or d["en"]


# --- How to get each document (matched by words in the document's name) -------------------
# "{hall}" is replaced with the citizen's own barangay hall when we know it.
DOC_GUIDE = [
    (r"school enrollment", {
        "en": "From the registrar of your child's school.",
        "fil": "Mula sa registrar ng paaralan ng inyong anak.",
        "ceb": "Gikan sa registrar sa eskwelahan sa imong anak.",
    }),
    (r"health center", {
        "en": "From your barangay health center.",
        "fil": "Mula sa inyong barangay health center.",
        "ceb": "Gikan sa inyong barangay health center.",
    }),
    (r"voter", {
        "en": "From the Commission on Elections (Comelec) office.",
        "fil": "Mula sa opisina ng Commission on Elections (Comelec).",
        "ceb": "Gikan sa opisina sa Commission on Elections (Comelec).",
    }),
    (r"cedula", {
        "en": "Since you live in Cebu City, get your cedula at the Cebu City Treasurer's Office.",
        "fil": "Dahil taga-Cebu City kayo, sa Cebu City Treasurer's Office kayo kukuha ng cedula.",
        "ceb": "Tungod kay taga-Cebu City ka, sa Cebu City Treasurer's Office nimo makuha ang cedula.",
    }),
    (r"marriage", {
        "en": "From the Philippine Statistics Authority (PSA) or the Cebu City Civil Registrar. Just bring a valid ID in case they ask for it.",
        "fil": "Mula sa Philippine Statistics Authority (PSA) o sa Cebu City Civil Registrar. Magdala lang ng valid ID, baka kailanganin.",
        "ceb": "Gikan sa Philippine Statistics Authority (PSA) o sa Cebu City Civil Registrar. Pagdala lang og valid ID basin kinahanglanon.",
    }),
    (r"sketch", {
        "en": "Draw it yourself on the back of the application form.",
        "fil": "Kayo ang gumuhit nito sa likod ng application form.",
        "ceb": "Ikaw ang modrowing niini sa likod sa application form.",
    }),
    (r"registry form", {
        "en": "Ask the office for a copy when you apply.",
        "fil": "Humingi ng kopya sa opisina pag-apply ninyo.",
        "ceb": "Pangayo og kopya sa opisina inig aplay nimo.",
    }),
    # TUPAD: seniors (DOLE DO 239-23 Sec. 11), pregnant women and PWDs (DOLE Region VII, Dec 2026).
    (r"fit to work", {
        "en": "Only if the person joining is 60 or older, pregnant, or a person with disability. From your local health unit or a private health office.",
        "fil": "Kung ang sasali ay 60 taong gulang pataas, buntis, o may kapansanan lang. Mula sa local health unit o pribadong health office.",
        "ceb": "Kung ang moapil 60 anyos pataas, mabdos, o adunay kakulangan lang. Gikan sa local health unit o pribadong health office.",
    }),
    (r"request for the assistive device", {
        "en": "From the attending doctor at a hospital or clinic, dated within the last 3 months, with the doctor's name, license number and signature.",
        "fil": "Mula sa doktor sa ospital o klinika, may petsang pasok sa huling 3 buwan, at may pangalan, license number at pirma ng doktor.",
        "ceb": "Gikan sa doktor sa ospital o klinika, may petsa nga sulod sa miaging 3 ka bulan, ug may ngalan, license number ug pirma sa doktor.",
    }),
    (r"price quotation", {
        "en": "From the pharmacy, hospital or supplier giving the price, dated within the last 3 months, with the issuing officer's name and signature.",
        "fil": "Mula sa botika, ospital o supplier na nagbigay ng presyo, may petsang pasok sa huling 3 buwan, at may pangalan at pirma ng nag-isyu.",
        "ceb": "Gikan sa botika, ospital o supplier nga naghatag sa presyo, may petsa nga sulod sa miaging 3 ka bulan, ug may ngalan ug pirma sa nag-isyu.",
    }),
    (r"transport help", {
        "en": "Bring the one that fits why you're traveling: a police blotter, a doctor's certificate saying you're fit to travel, a jail release order, a court order or subpoena, or a death certificate.",
        "fil": "Dalhin ang tugma sa dahilan ng inyong biyahe: police blotter, sertipiko ng doktor na kaya ninyong bumiyahe, release order mula sa kulungan, court order o subpoena, o death certificate.",
        "ceb": "Dad-a ang mohaum sa rason sa imong biyahe: police blotter, sertipiko sa doktor nga makabiyahe ka, release order gikan sa prisohan, court order o subpoena, o death certificate.",
    }),
    (r"statement of account|school id", {
        "en": "From the school registrar or the office where the student is enrolled. Any one of these is enough.",
        "fil": "Mula sa registrar ng paaralan o sa opisina kung saan naka-enroll ang estudyante. Sapat na ang isa sa mga ito.",
        "ceb": "Gikan sa registrar sa eskwelahan o sa opisina diin naka-enroll ang estudyante. Igo na ang usa niini.",
    }),
    (r"papers for your situation", {
        "en": "Overseas workers in distress: a passport or travel papers and a certificate from OWWA or the barangay. Rescued persons: a social worker's certificate. Stranded travelers without an ID: a medical certificate or a PNP travel authority. The office will tell you exactly what to bring.",
        "fil": "Overseas worker na nangangailangan: passport o travel papers at sertipiko mula sa OWWA o barangay. Na-rescue: sertipiko mula sa social worker. Stranded na walang ID: medical certificate o travel authority mula sa PNP. Sasabihin ng opisina kung ano mismo ang dadalhin.",
        "ceb": "Overseas worker nga nanginahanglan: passport o travel papers ug sertipiko gikan sa OWWA o barangay. Na-rescue: sertipiko gikan sa social worker. Stranded nga walay ID: medical certificate o travel authority gikan sa PNP. Isulti sa opisina kung unsa gyud ang dad-on.",
    }),
    (r"promissory note from the funeral parlor", {
        "en": "Only if there is an unpaid balance for the burial. From the funeral parlor, signed by its staff and by you.",
        "fil": "Kung may natitira lang na babayaran sa libing. Mula sa punerarya, may pirma ng kanilang staff at ninyo.",
        "ceb": "Kung naay nahabilin pa nga bayranan sa lubong. Gikan sa punerarya, may pirma sa ilang staff ug nimo.",
    }),
    (r"certificate of balance|promissory", {
        "en": "Only if the patient has already left the hospital. From the hospital's billing or credit and collection office.",
        "fil": "Kung nakalabas na lang ng ospital ang pasyente. Mula sa billing o credit and collection office ng ospital.",
        "ceb": "Kung nakagawas na lang sa ospital ang pasyente. Gikan sa billing o credit and collection office sa ospital.",
    }),
    (r"authorization letter", {
        "en": "Written and signed by the person getting the help. An immediate family member doesn't need one.",
        "fil": "Isinulat at pinirmahan ng taong tutulungan. Hindi ito kailangan ng malapit na kapamilya.",
        "ceb": "Gisulat ug gipirmahan sa tawo nga tabangan. Dili kini kinahanglan sa suod nga pamilya.",
    }),
    (r"barangay cert|indigency|certification of the incident|barangay certification", {
        "en": "Go to {hall} and ask for one. Just bring a valid ID in case they ask for it.\nIt's usually free or costs a little. If you can't pay, ask for a Certificate of Indigency.",
        "fil": "Pumunta sa {hall} at humingi nito. Magdala lang ng valid ID, baka kailanganin.\nKadalasang libre o maliit lang ang bayad. Kung hindi kaya, humingi ng Certificate of Indigency.",
        "ceb": "Adto sa {hall} ug pangayo niini. Pagdala lang og valid ID basin kinahanglanon.\nKasagaran libre o gamay ra ang bayad. Kung dili kaya, pangayo og Certificate of Indigency.",
    }),
    (r"birth certificate", {
        "en": "From the Philippine Statistics Authority (PSA): go to a PSA Serbilis outlet in Cebu City, or order online at psaserbilis.com.ph. Just bring a valid ID in case they ask for it.\nThere is a fee (about ₱155 at the counter).",
        "fil": "Mula sa Philippine Statistics Authority (PSA): pumunta sa PSA Serbilis outlet sa Cebu City, o mag-order online sa psaserbilis.com.ph. Magdala lang ng valid ID, baka kailanganin.\nMay bayad (mga ₱155 sa counter).",
        "ceb": "Gikan sa Philippine Statistics Authority (PSA): adto sa PSA Serbilis outlet sa Cebu City, o pag-order online sa psaserbilis.com.ph. Pagdala lang og valid ID basin kinahanglanon.\nNaay bayad (mga ₱155 sa counter).",
    }),
    (r"valid|government-issued id", {
        "en": "Any government ID will do: National ID (PhilID), UMID, driver's license, postal ID or voter's ID.\nNo ID yet? The National ID is free. Ask {hall} when you can register.",
        "fil": "Kahit anong government ID ay puwede: National ID (PhilID), UMID, driver's license, postal ID o voter's ID.\nWala pa kayong ID? Libre ang National ID. Itanong sa {hall} kung kailan puwedeng magparehistro.",
        "ceb": "Bisan unsang government ID puwede: National ID (PhilID), UMID, driver's license, postal ID o voter's ID.\nWala pa kay ID? Libre ang National ID. Pangutana sa {hall} kanus-a puwede magparehistro.",
    }),
    (r"photo", {
        "en": "Any photo studio, or a clear recent photo on a plain background.",
        "fil": "Sa kahit anong photo studio, o malinaw na bagong litrato na plain ang background.",
        "ceb": "Sa bisan unsang photo studio, o klaro nga bag-ong litrato nga plain ang background.",
    }),
    (r"medical|clinical|hospital bill|prescription|laboratory|disability", {
        "en": "From the hospital or clinic treating the patient: ask the records or billing section, or the attending doctor.",
        "fil": "Mula sa ospital o klinika na gumagamot sa pasyente: magtanong sa records o billing section, o sa doktor.",
        "ceb": "Gikan sa ospital o klinika nga nagtambal sa pasyente: pangutana sa records o billing section, o sa doktor.",
    }),
    (r"death certificate", {
        "en": "Registered at the Cebu City Civil Registrar (Cebu City Hall). The funeral parlor usually helps with this.",
        "fil": "Ipinaparehistro sa Cebu City Civil Registrar (Cebu City Hall). Kadalasang tumutulong dito ang punerarya.",
        "ceb": "Iparehistro sa Cebu City Civil Registrar (Cebu City Hall). Kasagaran motabang niini ang punerarya.",
    }),
    (r"funeral|transfer permit", {
        "en": "From the funeral parlor handling the burial; they usually process the permits too.",
        "fil": "Mula sa puneraryang humahawak sa libing; kadalasang sila rin ang nag-aasikaso ng permit.",
        "ceb": "Gikan sa punerarya nga nag-atiman sa lubong; kasagaran sila ang moproseso sa permit.",
    }),
    (r"police|fire protection|bfp", {
        "en": "From the police station or Bureau of Fire Protection station that responded to the incident.",
        "fil": "Mula sa istasyon ng pulis o Bureau of Fire Protection na rumesponde sa insidente.",
        "ceb": "Gikan sa istasyon sa pulis o Bureau of Fire Protection nga mitubag sa insidente.",
    }),
    (r"case study|case summary", {
        "en": "You don't prepare this: a social worker writes it when you apply at the social welfare office.",
        "fil": "Hindi ninyo ito ihahanda: isang social worker ang gagawa nito pag-apply ninyo sa social welfare office.",
        "ceb": "Dili nimo kini andamon: usa ka social worker ang mohimo niini inig aplay nimo sa social welfare office.",
    }),
    # TUPAD: DOLE and its partner fill out the Beneficiary Profile with the worker during profiling
    # (DOLE DO 239-23 Sec. 10(a), Annex D; DOLE Region VII validation, Dec 2026).
    (r"beneficiary profile", {
        "en": "You don't prepare this: DOLE and its partner (your LGU or barangay) fill it out with you during profiling.",
        "fil": "Hindi ninyo ito ihahanda: ang DOLE at ang partner nito (inyong LGU o barangay) ang sasagot nito kasama ninyo sa profiling.",
        "ceb": "Dili nimo kini andamon: ang DOLE ug ang partner niini (inyong LGU o barangay) ang mosulat niini uban nimo sa profiling.",
    }),
    (r"application form", {
        "en": "Given to you at the office when you apply.",
        "fil": "Ibibigay sa inyo sa opisina pag-apply ninyo.",
        "ceb": "Ihatag kanimo sa opisina inig aplay nimo.",
    }),
    (r"solo parent id", {
        "en": "Free, from the Solo Parent Office of the Cebu City Department of Social Welfare and Services. Bring your children's birth certificates and a sworn affidavit that you raise them alone and don't live with a partner. Other papers depend on your situation, like your spouse's death certificate. It's ready within 7 working days and is renewed every year.",
        "fil": "Libre, mula sa Solo Parent Office ng Cebu City Department of Social Welfare and Services. Magdala ng birth certificate ng mga anak at sinumpaang salaysay na mag-isa ninyo silang pinapalaki at wala kayong kinakasama. Ang ibang papeles ay depende sa inyong sitwasyon, gaya ng death certificate ng asawa. Handa ito sa loob ng 7 araw ng trabaho at nire-renew taon-taon.",
        "ceb": "Libre, gikan sa Solo Parent Office sa Cebu City Department of Social Welfare and Services. Pagdala og birth certificate sa mga anak ug sinumpaang pamahayag nga ikaw ra ang nagpadako nila ug wala kay kauban nga partner. Ang ubang papeles depende sa imong kahimtang, sama sa death certificate sa bana o asawa. Andam kini sulod sa 7 ka adlaw sa trabaho ug i-renew matag tuig.",
    }),
    (r"osca", {
        "en": "Go straight to the Office of Senior Citizens Affairs (OSCA) at Cebu City Hall, Magallanes St., Cebu City (near Puso Village). Bring proof of age and a barangay certificate.",
        "fil": "Dumiretso sa Office of Senior Citizens Affairs (OSCA) sa Cebu City Hall, Magallanes St., Cebu City (malapit sa Puso Village). Magdala ng patunay ng edad at barangay certificate.",
        "ceb": "Diretso sa Office of Senior Citizens Affairs (OSCA) sa Cebu City Hall, Magallanes St., Cebu City (duol sa Puso Village). Pagdala og pamatuod sa edad ug barangay certificate.",
    }),
    (r"bank|e-wallet", {
        "en": "Your own bank, GCash or Maya account details (account name and number).",
        "fil": "Detalye ng sarili ninyong bank, GCash o Maya account (pangalan at numero).",
        "ceb": "Detalye sa imong kaugalingong bank, GCash o Maya account (ngalan ug numero).",
    }),
    (r"job loss|no regular work", {
        "en": "A termination notice or certificate from your employer; if your work was informal, a barangay certification from {hall}.",
        "fil": "Termination notice o certificate mula sa employer; kung arawan ang trabaho, barangay certification mula sa {hall}.",
        "ceb": "Termination notice o certificate gikan sa employer; kung adlaw-adlaw ang trabaho, barangay certification gikan sa {hall}.",
    }),
]
DOC_DEFAULT = {
    "en": "Ask the office where you apply what they accept.",
    "fil": "Itanong sa opisinang pag-a-apply-an kung ano ang tinatanggap nila.",
    "ceb": "Pangutana sa opisina nga imong aplayan kung unsa ang ilang dawaton.",
}
YOUR_HALL = {"en": "your barangay hall", "fil": "inyong barangay hall", "ceb": "inyong barangay hall"}

# --- Which office handles each program (matched by words in the program's name) ------------
PROGRAM_OFFICE = [
    (r"crisis situations|aics", "DSWD Crisis Intervention Section (AICS)"),
    (r"pantawid|4ps", "DSWD Field Office VII"),
    # Cebu City residents register at the Tri-City Field Office (Cebu, Mandaue, Lapu-Lapu); the
    # Provincial Field Office covers the province (DOLE Region VII validation form, Dec 2026).
    (r"tupad|displaced workers", "DOLE Tri-City Field Office (Region VII)"),
    (r"social pension|solo parent", "Cebu City Dept. of Social Welfare and Services"),
]
# The short office name in step 2's title ("Adto sa opisina sa DSWD").
PROGRAM_OFFICE_SHORT = [
    (r"crisis situations|aics", "DSWD (AICS)"),
    (r"pantawid|4ps", "DSWD"),
    (r"tupad|displaced workers", "DOLE"),
    (r"social pension|solo parent", "City Social Welfare (DSWS)"),
    (r"pwd|disability", "PDAO"),
    (r"senior citizen id|osca", "OSCA"),
]
# Offices not in the Office Directory whose address we know: shown directly, with no
# "ask your barangay hall" step (mentor: be direct).
PROGRAM_OFFICE_FIXED = [
    (r"pwd|disability", {"name": "Cebu City Persons with Disability Affairs Office (PDAO)", "address": "BUB Building, behind the DSWS building, Katipunan St., Labangon, Cebu City", "hours": None, "phone": None}),
    (r"senior citizen id|osca", {"name": "Office of Senior Citizens Affairs (OSCA)", "address": "Cebu City Hall, Magallanes St., Cebu City (near Puso Village)", "hours": "Mon–Fri, 8:00 AM – 5:00 PM", "phone": None}),
]
# Programs run by city offices not in the directory yet: say who, and to ask the barangay hall.
PROGRAM_OFFICE_TEXT = [
    (r"pwd|disability", {"en": "Cebu City Persons with Disability Affairs Office (PDAO)", "fil": "Cebu City Persons with Disability Affairs Office (PDAO)", "ceb": "Cebu City Persons with Disability Affairs Office (PDAO)"}),
    (r"senior citizen id|osca", {"en": "Office of Senior Citizens Affairs (OSCA)", "fil": "Office of Senior Citizens Affairs (OSCA)", "ceb": "Office of Senior Citizens Affairs (OSCA)"}),
]

STEP = {
    "docs": {"en": "Get your documents ready", "fil": "Ihanda ang mga dokumento", "ceb": "Andama ang mga dokumento"},
    "docs_all": {"en": "You already have everything on the list. Bring the originals and a photocopy of each.", "fil": "Kumpleto na kayo. Dalhin ang orihinal at isang photocopy ng bawat isa.", "ceb": "Kompleto na ka. Dad-a ang orihinal ug usa ka photocopy sa matag usa."},
    "go": {"en": "Go to the office", "fil": "Pumunta sa opisina", "ceb": "Adto sa opisina"},
    "go_named": {"en": "Go to the {office} office", "fil": "Pumunta sa opisina ng {office}", "ceb": "Adto sa opisina sa {office}"},
    "go_ask": {"en": "Ask {hall} where {office} is right now, or call the City Social Welfare office.", "fil": "Itanong sa {hall} kung nasaan ngayon ang {office}, o tawagan ang City Social Welfare office.", "ceb": "Pangutana sa {hall} kung asa karon ang {office}, o tawagi ang City Social Welfare office."},
    "there": {"en": "What happens there", "fil": "Ano ang mangyayari doon", "ceb": "Unsa ang mahitabo didto"},
    "there_text": {
        "en": "Say you want to apply for {program}. Staff will check your documents and may ask a few questions, like the ones in this chat. They make the final decision and tell you the next step.",
        "fil": "Sabihing gusto ninyong mag-apply sa {program}. Susuriin ng staff ang mga dokumento at maaaring magtanong, katulad ng nasa chat. Sila ang magpapasya at magsasabi ng susunod na hakbang.",
        "ceb": "Ingna nga gusto ka moaplay sa {program}. Susihon sa staff ang mga dokumento ug basin mangutana, sama sa naa sa chat. Sila ang modesisyon ug mosulti sa sunod nga lakang.",
    },
    "there_text_selected": {
        "en": "Ask if your household is already listed for {program} or can be assessed. DSWD selects the households, so staff will tell you what happens next and what to bring.",
        "fil": "Itanong kung nakalista na ang inyong pamilya sa {program} o kung maaari itong masuri. DSWD ang pumipili ng mga pamilya, kaya sasabihin ng staff ang susunod na mangyayari at kung ano ang dadalhin.",
        "ceb": "Pangutana kung nalista na ang inyong pamilya sa {program} o kung masusi ba kini. DSWD ang mopili sa mga pamilya, busa isulti sa staff ang sunod nga mahitabo ug unsa ang dad-on.",
    },
    # TUPAD (DOLE DO 239-23 Sec. 7, 8, 10): what a citizen should know before signing up.
    "there_text_tupad": {
        "en": "Ask to be listed for the next TUPAD project. The work lasts 10 to 90 days, at most 8 hours a day, and is paid the regional minimum wage within 7 working days after DOLE receives the attendance sheet and completion report. Only one member of a family can join, once a year (more often only after a disaster). Nobody is allowed to ask you for money to join.",
        "fil": "Hilinging maisama sa susunod na TUPAD project. Ang trabaho ay 10 hanggang 90 araw, hanggang 8 oras bawat araw, at may bayad na regional minimum wage sa loob ng 7 araw ng trabaho mula nang matanggap ng DOLE ang attendance sheet at completion report. Isang miyembro lang ng pamilya ang puwedeng sumali, isang beses bawat taon (higit pa lang kung may sakuna). Walang sinuman ang puwedeng humingi sa inyo ng pera para makasali.",
        "ceb": "Hangyoa nga malista ka sa sunod nga TUPAD project. Ang trabaho 10 hangtod 90 ka adlaw, hangtod 8 ka oras matag adlaw, ug bayran og regional minimum wage sulod sa 7 ka adlaw sa trabaho human madawat sa DOLE ang attendance sheet ug completion report. Usa lang ka miyembro sa pamilya ang makaapil, kausa matag tuig (labaw pa lang kung naay katalagman). Walay bisan kinsa nga tugotan nga mangayo nimo og kwarta aron makaapil.",
    },
    "dates": {"en": "Upcoming dates", "fil": "Mga paparating na petsa", "ceb": "Mga umaabot nga petsa"},
}

# --- Urgent help, by the crisis the citizen reported -----------------------------------------
# Phone numbers here are national hotlines; office numbers come from the Office Directory.
URGENT = {
    "emergency": {"name": {"en": "Emergency hotline", "fil": "Emergency hotline", "ceb": "Emergency hotline"}, "phone": "911",
                  "what": {"en": "Police, fire or ambulance, any time.", "fil": "Pulis, bumbero o ambulansya, anumang oras.", "ceb": "Pulis, bombero o ambulansya, bisan kanus-a."}},
    "redcross": {"name": {"en": "Philippine Red Cross", "fil": "Philippine Red Cross", "ceb": "Philippine Red Cross"}, "phone": "143",
                 "what": {"en": "Rescue, relief goods and blood.", "fil": "Rescue, relief goods at dugo.", "ceb": "Rescue, relief goods ug dugo."}},
    "malasakit": {"name": {"en": "Malasakit Center, Vicente Sotto Memorial Medical Center", "fil": "Malasakit Center, Vicente Sotto Memorial Medical Center", "ceb": "Malasakit Center, Vicente Sotto Memorial Medical Center"},
                  "address": "B. Rodriguez St., Cebu City",
                  "what": {"en": "Help with hospital bills from several agencies in one place.", "fil": "Tulong sa bayarin sa ospital mula sa iba't ibang ahensya sa iisang lugar.", "ceb": "Tabang sa bayronon sa ospital gikan sa nagkalain-laing ahensya sa usa ka lugar."}},
    "mental": {"name": {"en": "NCMH crisis hotline", "fil": "NCMH crisis hotline", "ceb": "NCMH crisis hotline"}, "phone": "1553",
               "what": {"en": "Free, 24/7, if you or someone in the family feels overwhelmed.", "fil": "Libre, 24/7, kung kayo o kapamilya ay nabibigatan.", "ceb": "Libre, 24/7, kung ikaw o pamilya nabug-atan."}},
    "aics": {"office": "DSWD Crisis Intervention Section (AICS)",
             "what": {"en": "Emergency cash help for medical, burial, fire and other crises.", "fil": "Pang-emergency na tulong pinansyal sa pagpapagamot, libing, sunog at iba pa.", "ceb": "Pang-emerhensya nga tabang pinansyal sa pagpatambal, lubong, sunog ug uban pa."}},
    "cswdo": {"office": "Cebu City Dept. of Social Welfare and Services",
              "what": {"en": "City social workers: relief, referrals and help with your papers.", "fil": "Mga social worker ng lungsod: relief, referral at tulong sa mga papeles.", "ceb": "Mga social worker sa siyudad: relief, referral ug tabang sa mga papeles."}},
    "dole": {"office": "DOLE Tri-City Field Office (Region VII)",
             "what": {"en": "Emergency work (TUPAD) and help after losing a job.", "fil": "Pansamantalang trabaho (TUPAD) at tulong pagkatapos mawalan ng trabaho.", "ceb": "Temporaryong trabaho (TUPAD) ug tabang human mawad-an og trabaho."}},
}
URGENT_BY_CRISIS = {
    "medical": ["emergency", "malasakit", "aics", "mental"],
    "death": ["aics", "cswdo", "mental"],
    "fire": ["emergency", "redcross", "cswdo", "aics"],
    "calamity": ["emergency", "redcross", "cswdo", "aics"],
    "job_loss": ["dole", "aics", "mental"],
}
URGENT_TITLE = {"en": "Need help right now?", "fil": "Kailangan ng tulong ngayon?", "ceb": "Kinahanglan og tabang karon?"}


def _hall_text(offices: list[dict], lang: str) -> tuple[str, dict | None]:
    hall = next((o for o in offices if is_barangay_hall(o["office_name"])), None)
    return (hall["office_name"] if hall else _t(YOUR_HALL, lang)), hall


def localized_doc_notes(programs: list[dict], offices: list[dict], lang: str) -> None:
    """Results page: in Filipino or Bisaya, show each document's "where to get it" guide in that
    language instead of the staff's English notes, so the page does not mix languages. English
    keeps the staff's notes; a document with no guide keeps its notes too."""
    if lang not in ("fil", "ceb"):
        return
    hall_name, _ = _hall_text(offices, lang)
    for p in programs:
        for d in p.get("documents", []):
            guide = next((g for pat, g in DOC_GUIDE if re.search(pat, d["document_name"], re.I)), None)
            if guide:
                d["notes"] = one_per_line(_t(guide, lang).format(hall=hall_name))


def urgent_contacts(crisis: str | None, directory: dict[str, dict], lang: str) -> list[dict]:
    out = []
    for key in URGENT_BY_CRISIS.get(crisis or "", []):
        c = URGENT[key]
        if "office" in c:
            o = directory.get(c["office"])
            if not o:
                continue
            out.append({"name": o["office_name"], "phone": o["contact_number"], "address": o["address"], "what": _t(c["what"], lang)})
        else:
            out.append({"name": _t(c["name"], lang), "phone": c.get("phone"), "address": c.get("address"), "what": _t(c["what"], lang)})
    return out


def _there_key(program_name: str) -> str:
    if re.search(r"pantawid|4ps", program_name, re.I):
        return "there_text_selected"
    if re.search(r"tupad|displaced workers", program_name, re.I):
        return "there_text_tupad"
    return "there_text"


def _go_title(program_name: str, lang: str) -> str:
    short = next((s for pat, s in PROGRAM_OFFICE_SHORT if re.search(pat, program_name, re.I)), None)
    return _t(STEP["go_named"], lang).format(office=short) if short else _t(STEP["go"], lang)


def build_plan(assessment: dict, crisis: str | None, have: set[str], directory: dict[str, dict], lang: str) -> dict:
    lang = lang if lang in L else "en"
    offices = assessment.get("offices", [])
    hall_name, hall = _hall_text(offices, lang)
    programs = []
    for p in assessment["programs"]:
        if p["status"] == "not_qualified":
            continue
        name = p["program_name"]
        # 1. documents
        docs = []
        for d in p.get("documents", []):
            if d["doc_id"] in have:
                docs.append({"document_name": d["document_name"], "have": True, "how": None, "is_mandatory": d["is_mandatory"]})
                continue
            guide = next((g for pat, g in DOC_GUIDE if re.search(pat, d["document_name"], re.I)), DOC_DEFAULT)
            docs.append({"document_name": d["document_name"], "have": False, "how": one_per_line(_t(guide, lang).format(hall=hall_name)), "is_mandatory": d["is_mandatory"]})
        # 2. where to go
        office = None
        office_note = None
        target = next((o for pat, o in PROGRAM_OFFICE if re.search(pat, name, re.I)), None)
        fixed = next((o for pat, o in PROGRAM_OFFICE_FIXED if re.search(pat, name, re.I)), None)
        if fixed:
            office = dict(fixed)
        elif target and target in directory:
            o = directory[target]
            office = {"name": o["office_name"], "address": o["address"], "hours": o["operating_hours"], "phone": o["contact_number"]}
        else:
            who = next((_t(t, lang) for pat, t in PROGRAM_OFFICE_TEXT if re.search(pat, name, re.I)), p["agency"])
            office_note = _t(STEP["go_ask"], lang).format(hall=hall_name, office=who)
            if hall:
                office = {"name": hall["office_name"], "address": hall["address"], "hours": hall["operating_hours"], "phone": hall["contact_number"]}
        programs.append({
            "program_id": p["program_id"],
            "program_name": name,
            "status": p["status"],
            "documents": docs,
            "all_documents_ready": bool(docs) and all(d["have"] for d in docs),
            "office": office,
            "office_note": office_note,
            "go_title": _go_title(name, lang),
            "what_happens": _t(STEP[_there_key(name)], lang).format(program=name),
            "schedules": p.get("schedules", []),
        })
    return {
        "urgent": urgent_contacts(crisis, directory, lang),
        "urgent_title": _t(URGENT_TITLE, lang),
        "programs": programs,
        "labels": {k: _t(STEP[k], lang) for k in ("docs", "docs_all", "go", "there", "dates")},
    }
