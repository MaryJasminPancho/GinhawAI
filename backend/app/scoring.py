"""Vulnerability scoring + explainable eligibility evaluation.

Vulnerability scoring uses the trained XGBoost classifier (app/ml_scoring.py,
trained by `python -m ml.train`); its top contributing factors come from the
model's exact Tree SHAP contributions. If no trained model is installed,
`rule_based_score` (transparent points based on PSA poverty indicators) is used.

Eligibility is evaluated directly against the rules stored in
eligibility_criteria — the same rows LGU staff edit in the admin console.
"""

import re
from datetime import date

# PSA 2023 poverty statistics (approximate monthly, per person).
FOOD_THRESHOLD_MONTHLY = 1950
POVERTY_THRESHOLD_MONTHLY = 2790

TIERS = ("high", "moderate", "low")

# ---------------------------------------------------------------------------
# Friendly labels for attributes (used in explanations and the admin rule form)
# ---------------------------------------------------------------------------
ATTRIBUTE_LABELS = {
    "monthly_income": "Monthly household income (₱)",
    "household_size": "People in the household",
    "per_capita_income": "Monthly income per person (₱)",
    "age": "Age of the applicant",
    "employment_status": "Employment status",
    "housing_type": "Housing situation",
    "barangay_code": "Barangay",
    "has_children_0_18": "Has children 0–18",
    "has_pregnant_member": "Has a pregnant member",
    "has_member_age_0_18_or_pregnant": "Has children 0–18 or a pregnant member",
    "children_0_18": "Has children 0–18",
    "has_pwd": "Has a household member with disability (PWD)",
    "has_senior_member": "Has a household member aged 60 or older (senior citizen)",
    "is_pwd": "Has a household member with disability (PWD)",
    "is_solo_parent": "Solo parent",
    "crisis_type": "Current crisis",
    "has_crisis": "Currently facing a crisis",
    "help_needed": "Help needed",
    "is_unemployed": "Currently without work",
    "is_indigent_or_vulnerable": "Low-income or vulnerable household",
    "belongs_to_priority_worker_group": "Belongs to a priority worker group",
    # Can't be known from the chat — verified at the office:
    "listed_in_targeting_system": "Listed in the DSWD Listahanan / targeting system",
    "not_government_employee_or_elected_official": "Not a government employee or elected official",
    "not_receiving_other_dswd_program": "Not receiving a similar DSWD program",
    "has_supporting_documents_for_assistance_type": "Has supporting documents for the type of help needed",
    "physically_fit_for_assigned_task": "Fit to work (required for applicants aged 60 or older)",
    "not_receiving_other_pension": "Not receiving another pension (SSS, GSIS, AFP/PNP or veterans)",
    "not_receiving_similar_assistance": "Not receiving similar government assistance at the same time",
    # TUPAD is for the person who will do the work. The chat's work question is about the household's
    # main earner, so the applicant's own work is checked at the office (DOLE DO 239-23 Sec. 5c, 8).
    "is_disadvantaged_worker": "You are a disadvantaged worker (displaced, vulnerable or marginalized)",
}

# The same labels in Filipino and Bisaya, for the citizen's "why" breakdown.
ATTRIBUTE_LABELS_LOCAL = {
    "fil": {
        "monthly_income": "Buwanang kita ng pamilya (₱)",
        "household_size": "Bilang ng nakatira sa bahay",
        "per_capita_income": "Buwanang kita kada tao (₱)",
        "age": "Edad ng aplikante",
        "employment_status": "Kalagayan ng trabaho",
        "housing_type": "Uri ng tirahan",
        "barangay_code": "Barangay",
        "has_children_0_18": "May anak na 0–18 taong gulang",
        "has_pregnant_member": "May buntis sa pamilya",
        "has_member_age_0_18_or_pregnant": "May anak na 0–18 taong gulang o buntis",
        "children_0_18": "May anak na 0–18 taong gulang",
        "has_pwd": "May miyembrong may kapansanan (PWD)",
        "has_senior_member": "May miyembrong 60 taong gulang pataas (senior citizen)",
        "is_pwd": "May miyembrong may kapansanan (PWD)",
        "is_solo_parent": "Solo parent",
        "crisis_type": "Kasalukuyang krisis",
        "has_crisis": "May kinakaharap na krisis ngayon",
        "help_needed": "Kailangang tulong",
        "is_unemployed": "Walang trabaho ngayon",
        "is_indigent_or_vulnerable": "Mababa ang kita o bulnerableng pamilya",
        "belongs_to_priority_worker_group": "Kabilang sa priority na grupo ng manggagawa",
        "listed_in_targeting_system": "Nakalista sa DSWD Listahanan",
        "not_government_employee_or_elected_official": "Hindi empleyado ng gobyerno o halal na opisyal",
        "not_receiving_other_dswd_program": "Hindi tumatanggap ng katulad na programa ng DSWD",
        "has_supporting_documents_for_assistance_type": "May dokumento para sa uri ng tulong na kailangan",
        "physically_fit_for_assigned_task": "Kayang magtrabaho (kailangan sa aplikanteng 60 taong gulang pataas)",
        "not_receiving_other_pension": "Walang ibang pensyon (SSS, GSIS, AFP/PNP o beterano)",
        "not_receiving_similar_assistance": "Hindi tumatanggap ng katulad na tulong mula sa gobyerno ngayon",
        "is_disadvantaged_worker": "Kayo ay disadvantaged na manggagawa (displaced, vulnerable o marginalized)",
    },
    "ceb": {
        "monthly_income": "Binulan nga kita sa pamilya (₱)",
        "household_size": "Gidaghanon sa nagpuyo sa balay",
        "per_capita_income": "Binulan nga kita matag tawo (₱)",
        "age": "Edad sa aplikante",
        "employment_status": "Kahimtang sa trabaho",
        "housing_type": "Klase sa puy-anan",
        "barangay_code": "Barangay",
        "has_children_0_18": "Adunay anak nga 0–18 anyos",
        "has_pregnant_member": "Adunay mabdos sa pamilya",
        "has_member_age_0_18_or_pregnant": "Adunay anak nga 0–18 anyos o mabdos",
        "children_0_18": "Adunay anak nga 0–18 anyos",
        "has_pwd": "Adunay miyembro nga may kakulangan (PWD)",
        "has_senior_member": "Adunay miyembro nga 60 anyos pataas (senior citizen)",
        "is_pwd": "Adunay miyembro nga may kakulangan (PWD)",
        "is_solo_parent": "Solo parent",
        "crisis_type": "Krisis karon",
        "has_crisis": "Adunay krisis karon",
        "help_needed": "Tabang nga gikinahanglan",
        "is_unemployed": "Walay trabaho karon",
        "is_indigent_or_vulnerable": "Ubos ang kita o bulnerable nga pamilya",
        "belongs_to_priority_worker_group": "Sakop sa priority nga grupo sa mga mamumuo",
        "listed_in_targeting_system": "Nalista sa DSWD Listahanan",
        "not_government_employee_or_elected_official": "Dili empleyado sa gobyerno o napiling opisyal",
        "not_receiving_other_dswd_program": "Wala nakadawat og susama nga programa sa DSWD",
        "has_supporting_documents_for_assistance_type": "Adunay dokumento para sa klase sa tabang nga gikinahanglan",
        "physically_fit_for_assigned_task": "Makahimo sa trabaho (kinahanglan sa aplikante nga 60 anyos pataas)",
        "not_receiving_other_pension": "Walay laing pensyon (SSS, GSIS, AFP/PNP o beterano)",
        "not_receiving_similar_assistance": "Wala nakadawat og susama nga tabang gikan sa gobyerno karon",
        "is_disadvantaged_worker": "Ikaw usa ka disadvantaged nga mamumuo (displaced, vulnerable o marginalized)",
    },
}

RULE_TEXT = {
    "pass": {"en": "Yours: {a} (needs {r}).", "fil": "Sa inyo: {a} (kailangan: {r}).", "ceb": "Imo: {a} (kinahanglan: {r})."},
    "fail": {
        "en": "Yours: {a}, but this program needs {r}.",
        "fil": "Sa inyo: {a}, pero ang kailangan ng programang ito ay {r}.",
        "ceb": "Imo: {a}, apan ang kinahanglan sa programa kay {r}.",
    },
    "unknown": {
        "en": "We couldn't check this from the chat — the office will verify it.",
        "fil": "Hindi ito masuri mula sa usapan — ang opisina ang magbe-verify nito.",
        "ceb": "Dili kini masusi gikan sa istorya — ang opisina ang mo-verify niini.",
    },
    "yes": {"en": "yes", "fil": "oo", "ceb": "oo"},
    "no": {"en": "no", "fil": "hindi", "ceb": "dili"},
    "one_of": {"en": "one of: {v}", "fil": "isa sa {v}", "ceb": "usa sa {v}"},
}

# Comparisons in words, so citizens don't have to read ">=" or "<=".
OP_TEXT = {
    ">=": {"en": "at least {v}", "fil": "hindi bababa sa {v}", "ceb": "dili mubaba sa {v}"},
    "<=": {"en": "{v} or less", "fil": "{v} o mas mababa", "ceb": "{v} o ubos pa"},
    ">": {"en": "more than {v}", "fil": "higit sa {v}", "ceb": "labaw sa {v}"},
    "<": {"en": "less than {v}", "fil": "mas mababa sa {v}", "ceb": "ubos sa {v}"},
    "!=": {"en": "not {v}", "fil": "hindi {v}", "ceb": "dili {v}"},
    "=": {"en": "{v}", "fil": "{v}", "ceb": "{v}"},
}


def _lang(lang: str) -> str:
    return lang if lang in ("en", "fil", "ceb") else "en"


def attribute_label(attr: str, lang: str = "en") -> str:
    local = ATTRIBUTE_LABELS_LOCAL.get(_lang(lang), {}).get(attr)
    return local or ATTRIBUTE_LABELS.get(attr, attr.replace("_", " ").capitalize())


def value_label(v: str, lang: str = "en") -> str:
    """Job / housing / crisis values in the citizen's language (the same words as the chat's answer chips)."""
    lang = _lang(lang)
    if lang != "en":
        from app.chatflow import CHIPS  # chatflow imports this module, so import lazily
        for slot in ("employment_status", "housing_type", "crisis_type", "help_needed"):
            for value, label in CHIPS[slot][lang]:
                if value == v:
                    return label[0].lower() + label[1:] if label[:2] != label[:2].upper() else label
        if v in VALUE_LABELS_LOCAL:
            return VALUE_LABELS_LOCAL[v][lang]
    return VALUE_LABELS.get(v, v)


# Attributes the evaluator can compute from the chat answers (shown in the admin rule form).
COMPUTED_ATTRIBUTES = [
    "monthly_income", "household_size", "per_capita_income", "age", "employment_status", "housing_type",
    "barangay_code", "has_children_0_18", "has_pregnant_member", "has_member_age_0_18_or_pregnant", "has_pwd", "has_senior_member", "is_solo_parent", "crisis_type", "has_crisis",
    "is_unemployed", "is_indigent_or_vulnerable", "belongs_to_priority_worker_group",
    "physically_fit_for_assigned_task",
]

EMPLOYMENT_VALUES = ["employed", "self_employed", "informal", "seasonal", "underemployed", "unemployed", "displaced"]
HOUSING_VALUES = ["owned", "rented", "with_relatives", "informal_settler"]
CRISIS_VALUES = ["none", "medical", "death", "fire", "calamity", "job_loss"]
# What the citizen needs help paying for. AICS asks for different papers for each (FO VII CC 2026 p. 150-155).
# "medical" and "death" match the crisis answers, so those AICS papers show for either question.
HELP_VALUES = ["none", "medical", "death", "transport", "education", "food", "assistive_device", "other_help"]
# Values a document can be limited to (document_requirements.for_crisis).
# "senior": only when the applicant is 60 or older (e.g. TUPAD's Certification of Fit to Work, DOLE DO 239-23 Sec. 11).
DOC_CONDITION_VALUES = CRISIS_VALUES[1:] + [v for v in HELP_VALUES[1:] if v not in CRISIS_VALUES] + ["senior"]

VALUE_LABELS = {
    "employed": "regular job", "self_employed": "self-employed / small business", "informal": "informal / daily wage",
    "seasonal": "seasonal work", "underemployed": "not enough work", "unemployed": "no work", "displaced": "recently lost job",
    "owned": "own house", "rented": "renting", "with_relatives": "living with relatives", "informal_settler": "informal settler",
    "none": "none", "medical": "medical emergency", "death": "death in the family", "fire": "fire", "calamity": "flood / typhoon / calamity",
    "job_loss": "sudden loss of income",
    "transport": "fare or transport", "education": "school expenses", "food": "food",
    "assistive_device": "a wheelchair, hearing aid or other device", "other_help": "other help",
    "senior": "the applicant is 60 or older",
}
# Document conditions that are not chat answers, in Filipino and Bisaya.
VALUE_LABELS_LOCAL = {
    "senior": {"fil": "ang aplikante ay 60 taong gulang pataas", "ceb": "ang aplikante 60 anyos pataas"},
}


def _has_senior(entities: dict):
    age = _num(entities.get("age"))
    if entities.get("has_senior") is True or (age is not None and age >= 60):
        return True
    if entities.get("has_senior") is False:
        return False
    return None


def _fit_to_work(entities: dict):
    """TUPAD fitness rule: required only when the applicant is 60 or older (DOLE DO 239-23 Sec. 8).
    Unknown age falls back to the answer, as before."""
    age = _num(entities.get("age"))
    if age is not None and age < 60:
        return True
    return entities.get("can_do_physical_work")


def derive_profile(entities: dict) -> dict:
    """Turn raw chat answers into every attribute a rule can reference."""
    income = _num(entities.get("monthly_income"))
    size = max(int(_num(entities.get("household_size")) or 1), 1)
    per_capita = income / size if income is not None else None
    employment = entities.get("employment_status")
    crisis = entities.get("crisis_type")
    has_pwd = entities.get("has_pwd")
    solo = entities.get("is_solo_parent")
    kids = entities.get("has_children_0_18")
    pregnant = entities.get("has_pregnant")
    # 4Ps covers households with children 0-18 OR a pregnant member (asked as two questions).
    kids_or_pregnant = True if (kids or pregnant) else (False if kids is False and pregnant is False else None)

    p = {
        "monthly_income": income,
        "household_size": size if entities.get("household_size") is not None else None,
        "per_capita_income": round(per_capita, 2) if per_capita is not None else None,
        "age": _num(entities.get("age")),
        "employment_status": employment,
        "housing_type": entities.get("housing_type"),
        "barangay_code": entities.get("barangay_code"),
        "has_children_0_18": kids,
        "has_member_age_0_18_or_pregnant": kids_or_pregnant,
        "has_pregnant_member": pregnant,
        "children_0_18": (1 if kids else 0) if kids is not None else None,
        "has_pwd": has_pwd,
        "is_pwd": has_pwd,
        # A senior in the household: the applicant (age 60+) or anyone else (the has_senior question).
        "has_senior_member": _has_senior(entities),
        "is_solo_parent": solo,
        "crisis_type": crisis,
        "has_crisis": (crisis not in (None, "none")) if crisis is not None else None,
        "help_needed": entities.get("help_needed"),
        # TUPAD (DOLE DO 239-23 Sec. 8, 11): only senior applicants (60+) must be fit to work. Under 60
        # the rule is met whatever the answer, so a person with a disability isn't turned away.
        "physically_fit_for_assigned_task": _fit_to_work(entities),
        "is_unemployed": (employment in ("unemployed", "displaced")) if employment else None,
        # Barangay hazard exposure (filled in by the assessment from the barangays table).
        "flood_level": entities.get("flood_level"),
        "landslide_level": entities.get("landslide_level"),
        "storm_surge_level": entities.get("storm_surge_level"),
    }
    if per_capita is not None:
        p["is_indigent_or_vulnerable"] = bool(
            per_capita <= POVERTY_THRESHOLD_MONTHLY * 1.5 or has_pwd or solo or p["has_crisis"]
        )
    if employment:
        p["belongs_to_priority_worker_group"] = bool(
            employment in ("displaced", "underemployed", "seasonal", "unemployed", "informal") or has_pwd or solo
        )
    return {k: v for k, v in p.items() if v is not None}


# ---------------------------------------------------------------------------
# Vulnerability score (placeholder for the XGBoost model)
# ---------------------------------------------------------------------------
FACTOR_TEXT = {
    "income": {
        "en": "Household income per person is {v} a month, {rel} the poverty line (₱{line:,}).",
        "fil": "Ang kita kada tao ay {v} kada buwan, {rel} sa poverty line (₱{line:,}).",
        "ceb": "Ang kita matag tawo kay {v} kada bulan, {rel} sa poverty line (₱{line:,}).",
    },
    "employment": {
        "en": "Main earner's work situation: {v}.",
        "fil": "Kalagayan ng trabaho: {v}.",
        "ceb": "Kahimtang sa trabaho: {v}.",
    },
    "housing": {"en": "Housing: {v}.", "fil": "Tirahan: {v}.", "ceb": "Puy-anan: {v}."},
    "crisis": {"en": "Currently facing a crisis: {v}.", "fil": "May kinakaharap na krisis: {v}.", "ceb": "Adunay krisis karon: {v}."},
    "pwd": {"en": "A household member has a disability.", "fil": "May miyembrong may kapansanan.", "ceb": "Adunay miyembro nga may kakulangan."},
    "senior": {"en": "There is a senior citizen (60+) in the household.", "fil": "May senior citizen (60 pataas) sa pamilya.", "ceb": "Adunay senior citizen (60 pataas) sa pamilya."},
    "solo": {"en": "Solo parent household.", "fil": "Solo parent ang nag-aalaga.", "ceb": "Solo parent ang nag-atiman."},
    "children": {"en": "There are children or a pregnant member to support.", "fil": "May mga anak o buntis na sinusuportahan.", "ceb": "Adunay mga bata o mabdos nga gisuportahan."},
    "size": {"en": "Large household of {v} people.", "fil": "Malaking pamilya na may {v} katao.", "ceb": "Dako nga pamilya nga adunay {v} ka tawo."},
    "age": {"en": "The applicant is {v} years old.", "fil": "Ang aplikante ay {v} taong gulang.", "ceb": "Ang aplikante {v} anyos na."},
    # Answers that lowered the need score ("what lowered it")
    "no_crisis": {"en": "No emergency right now.", "fil": "Walang emergency ngayon.", "ceb": "Walay emerhensya karon."},
    "no_pwd": {"en": "No household member has a disability.", "fil": "Walang miyembrong may kapansanan.", "ceb": "Walay miyembro nga may kakulangan."},
    "no_senior": {"en": "No one in the household is 60 or older.", "fil": "Walang miyembrong 60 pataas.", "ceb": "Walay miyembro nga 60 pataas."},
    "no_solo": {"en": "Not a solo parent household.", "fil": "Hindi solo parent.", "ceb": "Dili solo parent."},
    "no_children": {"en": "No children 0–18 or pregnant member.", "fil": "Walang anak na 0–18 o buntis.", "ceb": "Walay anak nga 0–18 o mabdos."},
    "hazard": {
        "en": "Your barangay has a {level} risk of {hazard}.",
        "fil": "May {level} panganib ng {hazard} sa inyong barangay.",
        "ceb": "Adunay {level} nga peligro sa {hazard} sa inyong barangay.",
    },
}

HAZARD_NAMES = {
    "flood_level": {"en": "flooding", "fil": "pagbaha", "ceb": "baha"},
    "landslide_level": {"en": "landslides", "fil": "pagguho ng lupa", "ceb": "pagdahili sa yuta"},
    "storm_surge_level": {"en": "storm surge", "fil": "daluyong ng bagyo (storm surge)", "ceb": "storm surge"},
}
# Filipino level words already carry their linker ("mababang", "mataas na").
LEVEL_WORDS = {
    "low": {"en": "low", "fil": "mababang", "ceb": "ubos"},
    "moderate": {"en": "moderate", "fil": "katamtamang", "ceb": "kasarangan"},
    "high": {"en": "high", "fil": "mataas na", "ceb": "taas"},
}


def hazard_text(field: str, level: str | None, lang: str) -> str | None:
    if level not in LEVEL_WORDS:
        return None  # none / not assessed: nothing to say
    return FACTOR_TEXT["hazard"][lang].format(level=LEVEL_WORDS[level][lang], hazard=HAZARD_NAMES[field][lang])

def hazard_notes(profile: dict, lang: str) -> list[str]:
    """Hazards of the citizen's barangay rated moderate or high, worst first. Shown as a note under
    "why this score" whether or not the hazard made the top reasons (the model already counts it).
    Low ones are left out so the note only appears when the risk is worth knowing about."""
    order = ["none", "low", "moderate", "high"]
    found = [h for h in HAZARD_NAMES if profile.get(h) in ("moderate", "high")]
    found.sort(key=lambda h: -order.index(profile[h]))
    return [t for h in found if (t := hazard_text(h, profile[h], lang))]


REL = {
    "en": {"below": "below", "near": "just above", "above": "above"},
    "fil": {"below": "mas mababa", "near": "bahagyang mas mataas", "above": "mas mataas"},
    "ceb": {"below": "ubos", "near": "gamay ra nga taas", "above": "taas"},
}

# About NEED only. Whether the household qualifies is a separate question, answered per
# program on the next page (2nd consultation: the score and the program results were confused).
TIER_MESSAGE = {
    "high": {
        "en": "Your household needs help soon. On the next page, see which programs you can apply for.",
        "fil": "Kailangan ng inyong pamilya ng tulong sa lalong madaling panahon. Sa susunod na pahina, tingnan kung saang mga programa kayo maaaring mag-apply.",
        "ceb": "Kinahanglan sa inyong pamilya ang tabang sa labing dali. Sa sunod nga panid, tan-awa kung asang mga programa ka makaaplay.",
    },
    "moderate": {
        "en": "Your household needs some help. On the next page, see which programs you can apply for.",
        "fil": "Nangangailangan ng kaunting tulong ang inyong pamilya. Sa susunod na pahina, tingnan kung saang mga programa kayo maaaring mag-apply.",
        "ceb": "Nanginahanglan og pipila ka tabang ang inyong pamilya. Sa sunod nga panid, tan-awa kung asang mga programa ka makaaplay.",
    },
    "low": {
        "en": "Your household's need is lower right now. You can still see which programs you can apply for on the next page.",
        "fil": "Mas mababa ang pangangailangan ng inyong pamilya ngayon. Makikita pa rin sa susunod na pahina kung saang mga programa kayo maaaring mag-apply.",
        "ceb": "Mas ubos ang panginahanglan sa inyong pamilya karon. Makita gihapon sa sunod nga panid kung asang mga programa ka makaaplay.",
    },
}


def _income_text(profile: dict, lang: str) -> str | None:
    pc = profile.get("per_capita_income")
    if pc is None:
        return None
    rel = "below" if pc <= POVERTY_THRESHOLD_MONTHLY else "near" if pc <= POVERTY_THRESHOLD_MONTHLY * 1.5 else "above"
    return FACTOR_TEXT["income"][lang].format(v=f"₱{pc:,.0f}", rel=REL[lang][rel], line=POVERTY_THRESHOLD_MONTHLY)


def _model_factor_text(field: str, profile: dict, lang: str) -> str | None:
    """Plain-language sentence for one answer that raised the model's high-risk score (None = not worth saying)."""
    if field in ("per_capita_income", "monthly_income"):
        return _income_text(profile, lang)
    if field == "employment_status" and profile.get("employment_status"):
        return FACTOR_TEXT["employment"][lang].format(v=value_label(profile["employment_status"], lang))
    if field == "housing_type" and profile.get("housing_type"):
        return FACTOR_TEXT["housing"][lang].format(v=value_label(profile["housing_type"], lang))
    if field == "crisis_type" and profile.get("has_crisis"):
        return FACTOR_TEXT["crisis"][lang].format(v=value_label(profile["crisis_type"], lang))
    if field == "has_pwd" and profile.get("has_pwd"):
        return FACTOR_TEXT["pwd"][lang]
    if field == "has_senior_member" and profile.get("has_senior_member"):
        return FACTOR_TEXT["senior"][lang]
    if field == "is_solo_parent" and profile.get("is_solo_parent"):
        return FACTOR_TEXT["solo"][lang]
    if field == "has_children_0_18" and profile.get("has_member_age_0_18_or_pregnant"):
        return FACTOR_TEXT["children"][lang]
    if field == "age" and profile.get("age"):
        return FACTOR_TEXT["age"][lang].format(v=int(profile["age"]))
    if field in HAZARD_NAMES:
        return hazard_text(field, profile.get(field), lang)
    return None


def _lowering_text(field: str, profile: dict, lang: str) -> str | None:
    """Plain sentence for an answer that LOWERED the need score (None = not worth saying)."""
    if field in ("per_capita_income", "monthly_income", "employment_status", "housing_type", "age"):
        return _model_factor_text(field, profile, lang)
    simple = {"crisis_type": ("has_crisis", "no_crisis"), "has_pwd": ("has_pwd", "no_pwd"), "has_senior_member": ("has_senior_member", "no_senior"),
              "is_solo_parent": ("is_solo_parent", "no_solo"), "has_children_0_18": ("has_member_age_0_18_or_pregnant", "no_children")}
    if field in simple and profile.get(simple[field][0]) is False:
        return FACTOR_TEXT[simple[field][1]][lang]
    return None


# Model answers whose Tree SHAP effect is smaller than this (log-odds) are left out of the
# explanation: they barely moved the score, and showing them ("you are 66", effect ~0) is noise.
MIN_MODEL_EFFECT = 0.05


def _pin_first(items: list, keep: str | None, limit: int, text=lambda item: item) -> list:
    """The first `limit` items, but always including `keep` (if present): it takes the last place
    instead of being cut. Used so a reported emergency is never missing from "why this score"."""
    shown = items[:limit]
    if keep is None or any(text(i) == keep for i in shown):
        return shown
    pinned = next((i for i in items if text(i) == keep), None)
    return shown if pinned is None else shown[: limit - 1] + [pinned]


def _breakdown(raising: list[tuple[str, float]], lowering: list[tuple[str, float]], keep: str | None = None) -> list[dict]:
    """"Why this score", for citizens: up to 4 answers that raised it and 2 that lowered it. "share" is
    each answer's effect compared with the strongest one shown (= 100), on ONE scale for both
    directions, so a small "lowered" answer never looks bigger than a strong "raised" one.
    `keep` (the emergency sentence) is always among the raised ones when it raised the score.
    The page turns it into big / some / small effect, not numbers."""
    up = _pin_first(raising, keep, 4, text=lambda i: i[0])
    shown = [("up", t, v) for t, v in up] + [("down", t, v) for t, v in lowering[:2]]
    strongest = max((v for _, _, v in shown), default=0) or 1
    return [{"text": t, "direction": d, "share": round(100 * v / strongest)} for d, t, v in shown]


def _score_with_model(profile: dict, lang: str) -> dict | None:
    """XGBoost tier and score; the top three factors come from its exact Tree SHAP contributions."""
    from app import ml_scoring

    result = ml_scoring.predict(profile)
    if result is None:
        return None
    # Income per person, total income and household size are one idea for a citizen
    # ("how much money is there per person"), so their exact contributions are added
    # together before ranking (Tree SHAP values are additive, so the sum is exact).
    grouped: dict[str, float] = {}
    for field, value in result["contributions"].items():
        key = "per_capita_income" if field in ("per_capita_income", "monthly_income", "household_size") else field
        grouped[key] = grouped.get(key, 0.0) + value
    # A reported emergency is always explained when it raised the score, even if other answers
    # weighed more (or its effect was small); answers that barely moved the score are left out.
    crisis = _model_factor_text("crisis_type", profile, lang) if grouped.get("crisis_type", 0) > 0 else None
    raising = [(t, v) for f, v in sorted(grouped.items(), key=lambda kv: -kv[1])
               if v > 0 and (t := _model_factor_text(f, profile, lang)) and (v >= MIN_MODEL_EFFECT or t == crisis)]
    lowering = [(t, -v) for f, v in sorted(grouped.items(), key=lambda kv: kv[1])
                if v <= -MIN_MODEL_EFFECT and (t := _lowering_text(f, profile, lang))]
    top = [t for t, _ in _pin_first(raising, crisis, 3, text=lambda i: i[0])]
    if not top:
        top = [t for t in [_income_text(profile, lang)] if t]
    return {
        "score": band_score(result["tier"], result["score"], MODEL_RAW_RANGE[result["tier"]]),
        "tier": result["tier"],
        "message": TIER_MESSAGE[result["tier"]][lang],
        "top_factors": top,
        "breakdown": _breakdown(raising, lowering, keep=crisis),
        "probabilities": result["probabilities"],
        "engine": ml_scoring.describe(),
    }


# The 0-100 number shown to citizens always sits inside its tier's band, so a "high" household
# never shows a lower number than a "moderate" one (2nd consultation: score and level must agree).
TIER_BANDS = {"low": (0, 33), "moderate": (34, 66), "high": (67, 100)}


def band_score(tier: str, raw: float, raw_range: tuple[float, float]) -> int:
    """Place a raw score inside its tier's band: where it sits in raw_range sets where it sits in the band."""
    lo, hi = TIER_BANDS[tier]
    r_lo, r_hi = raw_range
    position = 0.0 if r_hi <= r_lo else min(1.0, max(0.0, (raw - r_lo) / (r_hi - r_lo)))
    return round(lo + position * (hi - lo))


# Raw-score range each tier actually takes (model: 100 x (P(high) + 0.5 P(moderate)) on the
# 12,000 synthetic households; rule-based: its own 35 / 60 point cut-offs).
MODEL_RAW_RANGE = {"low": (0, 33), "moderate": (25, 75), "high": (70, 100)}
RULE_RAW_RANGE = {"low": (0, 34), "moderate": (35, 59), "high": (60, 100)}


def score_vulnerability(profile: dict, lang: str = "en") -> dict:
    lang = lang if lang in ("en", "fil", "ceb") else "en"
    return _score_with_model(profile, lang) or rule_based_score(profile, lang)


def rule_based_score(profile: dict, lang: str = "en") -> dict:
    """Transparent points-based score: the fallback when no trained model is installed,
    and the baseline the training report compares the model against."""
    lang = lang if lang in ("en", "fil", "ceb") else "en"
    factors: list[tuple[int, str]] = []

    per_capita = profile.get("per_capita_income")
    if per_capita is not None:
        if per_capita <= FOOD_THRESHOLD_MONTHLY:
            pts, rel = 40, "below"
        elif per_capita <= POVERTY_THRESHOLD_MONTHLY:
            pts, rel = 30, "below"
        elif per_capita <= POVERTY_THRESHOLD_MONTHLY * 1.5:
            pts, rel = 15, "near"
        else:
            pts, rel = 0, "above"
        factors.append((pts, FACTOR_TEXT["income"][lang].format(v=f"₱{per_capita:,.0f}", rel=REL[lang][rel], line=POVERTY_THRESHOLD_MONTHLY)))

    emp = profile.get("employment_status")
    emp_pts = {"unemployed": 15, "displaced": 15, "underemployed": 10, "informal": 10, "seasonal": 10, "self_employed": 5}.get(emp or "", 0)
    if emp:
        factors.append((emp_pts, FACTOR_TEXT["employment"][lang].format(v=value_label(emp, lang))))

    housing = profile.get("housing_type")
    h_pts = {"informal_settler": 12, "rented": 6, "with_relatives": 4}.get(housing or "", 0)
    if housing:
        factors.append((h_pts, FACTOR_TEXT["housing"][lang].format(v=value_label(housing, lang))))

    worst = max((["none", "low", "moderate", "high"].index(profile[h]) for h in HAZARD_NAMES if profile.get(h) in ("none", "low", "moderate", "high")), default=0)
    if worst >= 2:
        field = max((h for h in HAZARD_NAMES if profile.get(h)), key=lambda h: ["none", "low", "moderate", "high"].index(profile[h]))
        mult = 1.5 if profile.get("housing_type") == "informal_settler" else 1.0
        factors.append((round((6 if worst == 3 else 3) * mult), hazard_text(field, profile[field], lang)))
    if profile.get("has_crisis"):
        factors.append((15, FACTOR_TEXT["crisis"][lang].format(v=value_label(profile["crisis_type"], lang))))
    if profile.get("has_pwd"):
        factors.append((6, FACTOR_TEXT["pwd"][lang]))
    if profile.get("has_senior_member"):
        factors.append((4, FACTOR_TEXT["senior"][lang]))
    if profile.get("is_solo_parent"):
        factors.append((6, FACTOR_TEXT["solo"][lang]))
    if profile.get("has_member_age_0_18_or_pregnant"):
        factors.append((4, FACTOR_TEXT["children"][lang]))
    if (profile.get("household_size") or 0) >= 6:
        factors.append((4, FACTOR_TEXT["size"][lang].format(v=profile["household_size"])))

    score = min(100, sum(p for p, _ in factors))
    tier = "high" if score >= 60 else "moderate" if score >= 35 else "low"
    crisis = FACTOR_TEXT["crisis"][lang].format(v=value_label(profile["crisis_type"], lang)) if profile.get("has_crisis") else None
    raised = [(text, pts) for pts, text in sorted(factors, key=lambda f: -f[0]) if pts > 0]
    top = [t for t, _ in _pin_first(raised, crisis, 3, text=lambda i: i[0])]
    if not top and factors:
        top = [factors[0][1]]
    return {
        "score": band_score(tier, score, RULE_RAW_RANGE[tier]),
        "tier": tier,
        "message": TIER_MESSAGE[tier][lang],
        "top_factors": top,
        "breakdown": _breakdown(raised, [], keep=crisis),
        "engine": "Rule-based score (trained model not found)",
    }


# ---------------------------------------------------------------------------
# Eligibility rules
# ---------------------------------------------------------------------------
def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _as_bool(s: str):
    s = str(s).strip().lower()
    if s in ("true", "yes", "1", "oo"):
        return True
    if s in ("false", "no", "0", "hindi", "dili"):
        return False
    return None


def _split_list(threshold: str) -> list[str]:
    t = threshold.strip().lower()
    parts = t.split(",") if "," in t else t.split("_or_") if "_or_" in t else [t]
    return [p.strip() for p in parts if p.strip()]


def compare(actual, operator: str, threshold: str) -> bool:
    op = operator.strip()
    if op == "=":
        op = "=="
    if isinstance(actual, bool):
        expected = _as_bool(threshold)
        if op == "in":
            return str(actual).lower() in _split_list(threshold)
        if op == "!=":
            return actual != expected
        return actual == expected
    if isinstance(actual, (int, float)):
        if op == "in":
            return any(_num(x) == actual for x in _split_list(threshold))
        t = _num(threshold)
        if t is None:
            return False
        return {"<=": actual <= t, ">=": actual >= t, "<": actual < t, ">": actual > t, "==": actual == t, "!=": actual != t}.get(op, False)
    a = str(actual).strip().lower()
    options = _split_list(threshold)
    if op in ("in", "=="):
        return a in options
    if op == "!=":
        return a not in options
    return False


def _fmt(attr: str, v, lang: str = "en") -> str:
    if isinstance(v, bool):
        return RULE_TEXT["yes" if v else "no"][_lang(lang)]
    if attr in ("monthly_income", "per_capita_income") and isinstance(v, (int, float)):
        return f"₱{v:,.0f}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return value_label(str(v), lang)


def _fmt_requirement(attr: str, op: str, threshold: str, lang: str = "en") -> str:
    lang = _lang(lang)
    op = "=" if op in ("=", "==") else op
    if op == "in" or "_or_" in threshold or "," in threshold:
        opts = ", ".join(value_label(o, lang) for o in _split_list(threshold))
        return RULE_TEXT["one_of"][lang].format(v=opts)
    b = _as_bool(threshold)
    if b is not None and op == "=":
        return RULE_TEXT["yes" if b else "no"][lang]
    if attr in ("monthly_income", "per_capita_income") and _num(threshold) is not None:
        v = f"₱{_num(threshold):,.0f}"
    elif _num(threshold) is not None:
        v = _fmt(attr, _num(threshold), lang)
    else:
        v = value_label(threshold, lang)
    return OP_TEXT.get(op, OP_TEXT["="])[lang].format(v=v)


# Rules the chat doesn't ask about because nearly every applicant meets them. They count as met
# (a check mark), with a note on when the office can still turn the citizen down.
RULE_NOTES = {
    "not_government_employee_or_elected_official": {
        "en": "The office can still turn you down if you work for the government or hold an elected position.",
        "fil": "Maaari pa rin kayong hindi tanggapin ng opisina kung nagtatrabaho kayo sa gobyerno o may hawak kayong halal na posisyon.",
        "ceb": "Mahimo gihapon ka nga dili dawaton sa opisina kung nagtrabaho ka sa gobyerno o naghupot og napiling posisyon.",
    },
}
# Rules that stay "checked at the office" (?), with a note on what to do in the meantime.
OFFICE_NOTES = {
    "not_receiving_other_pension": {
        "en": "If the senior already gets a pension (SSS, GSIS, AFP/PNP or veteran's), they won't qualify. Otherwise, go ahead and gather the documents below.",
        "fil": "Kung may natatanggap nang pensyon ang senior (SSS, GSIS, AFP/PNP o pang-beterano), hindi siya kwalipikado. Kung wala, ihanda na ang mga dokumento sa ibaba.",
        "ceb": "Kung naa nay pensyon ang senior (SSS, GSIS, AFP/PNP o sa beterano), dili siya kwalipikado. Kung wala, andama na ang mga dokumento sa ubos.",
    },
    # TUPAD: about the person who will work, not the main earner the chat asked about. The three
    # groups are DOLE DO 239-23 Sec. 5(c)'s "disadvantaged workers" (DOLE Region VII validation, Dec 2026).
    "is_disadvantaged_worker": {
        "en": "TUPAD looks at your own work, not the main earner's. You may join if you are displaced (you lost your job or livelihood, or don't have enough work), vulnerable (informal or seasonal work with low or unstable pay), or marginalized (left out of jobs, schooling or health services because of poverty, distance, culture or gender). Only one member of a family can join.",
        "fil": "Ang tinitingnan ng TUPAD ay ang sarili ninyong trabaho, hindi ang sa pinakamalaki ang kita sa pamilya. Puwede kayong sumali kung kayo ay displaced (nawalan ng trabaho o kabuhayan, o kulang ang trabaho), vulnerable (impormal o seasonal na trabaho na maliit o hindi tiyak ang kita), o marginalized (napag-iwanan sa trabaho, pag-aaral o serbisyong pangkalusugan dahil sa kahirapan, layo ng lugar, kultura o kasarian). Isang miyembro lang ng pamilya ang puwedeng sumali.",
        "ceb": "Ang gitan-aw sa TUPAD kay ang imong kaugalingong trabaho, dili ang sa labing dako ang kita sa pamilya. Makaapil ka kung ikaw displaced (nawad-an og trabaho o panginabuhian, o kulang ang trabaho), vulnerable (impormal o seasonal nga trabaho nga gamay o dili sigurado ang kita), o marginalized (nabiyaan sa trabaho, pag-eskwela o serbisyo sa panglawas tungod sa kakabos, layo sa lugar, kultura o kasarian). Usa lang ka miyembro sa pamilya ang makaapil.",
    },
}
# TUPAD's own version: DOLE DO 239-23 Sec. 8 bars government employees but says nothing about
# elected positions, so the TUPAD note leaves that phrase out.
TUPAD_RULE_NOTE = {
    "en": "The office can still turn you down if you work for the government.",
    "fil": "Maaari pa rin kayong hindi tanggapin ng opisina kung nagtatrabaho kayo sa gobyerno.",
    "ceb": "Mahimo gihapon ka nga dili dawaton sa opisina kung nagtrabaho ka sa gobyerno.",
}
# TUPAD bars government employees regardless of status (permanent, contractual, project-based), including
# anyone the government pays a regular honorarium or allowance (DOLE DO 239-23 Sec. 8).
TUPAD_GOV_NOTE = {
    "en": " This includes permanent, contractual and project-based employees, and anyone paid a regular honorarium or allowance by the government, like a barangay tanod or health worker.",
    "fil": " Kasama rito ang permanente, contractual at project-based na empleyado, at ang sinumang binabayaran ng gobyerno ng regular na honorarium o allowance, gaya ng barangay tanod o health worker.",
    "ceb": " Apil niini ang permanente, contractual ug project-based nga empleyado, ug bisan kinsa nga gibayran sa gobyerno og regular nga honorarium o allowance, sama sa barangay tanod o health worker.",
}


def _rule_note(attr: str, program_name: str, lang: str) -> str | None:
    note = RULE_NOTES.get(attr, {}).get(lang)
    if note and attr == "not_government_employee_or_elected_official" and re.search(r"tupad", program_name, re.I):
        note = TUPAD_RULE_NOTE[lang] + TUPAD_GOV_NOTE[lang]
    return note


# Plain sentences for "Why you qualify / don't qualify" (3rd consultation: explain it the way a
# person would, e.g. "your income per person is below the ₱2,790 poverty line", not
# "Yours: yes (needs: yes)"). Rules without a sentence here fall back to RULE_TEXT.
# Each sentence says what the program looks for, what the citizen answered, and what that means.
_LOW = {
    "en": "This program is for families with a low income or in a crisis.",
    "fil": "Para sa mga pamilyang mababa ang kita o may krisis ang programang ito.",
    "ceb": "Para kini nga programa sa mga pamilya nga ubos ang kita o naay krisis.",
}
_KIDS = {
    "en": "This program is for families with children aged 0 to 18 or a pregnant member.",
    "fil": "Para sa mga pamilyang may anak na 0 hanggang 18 taong gulang o may buntis ang programang ito.",
    "ceb": "Para kini nga programa sa mga pamilya nga naay anak nga 0 hangtod 18 anyos o naay mabdos.",
}
_SOLO = {"en": "This program is for solo parents.", "fil": "Para sa mga solo parent ang programang ito.", "ceb": "Para kini nga programa sa mga solo parent."}
_PWD = {
    "en": "This program is for families with a member who has a disability.",
    "fil": "Para sa mga pamilyang may miyembrong may kapansanan ang programang ito.",
    "ceb": "Para kini nga programa sa mga pamilya nga naay miyembro nga may kakulangan.",
}
_SENIOR = {
    "en": "This program is for families with a member aged 60 or older.",
    "fil": "Para sa mga pamilyang may miyembrong 60 taong gulang pataas ang programang ito.",
    "ceb": "Para kini nga programa sa mga pamilya nga naay miyembro nga 60 anyos pataas.",
}
_WORK = {
    "en": "This program is for workers without regular work: no work, not enough work, seasonal or daily-wage work, or a job recently lost.",
    "fil": "Para sa mga manggagawang walang regular na trabaho ang programang ito: walang trabaho, kulang ang trabaho, pana-panahon, arawan, o kakatanggal lang sa trabaho.",
    "ceb": "Para kini nga programa sa mga mamumuo nga walay regular nga trabaho: walay trabaho, kulang ang trabaho, seasonal, adlaw-adlaw, o bag-o lang natangtang.",
}
_FIT = {
    "en": "Applicants aged 60 or older may join if they are fit to work and won't do hazardous work.",
    "fil": "Puwedeng sumali ang aplikanteng 60 taong gulang pataas kung kaya pa nilang magtrabaho at hindi sila gagawa ng mapanganib na trabaho.",
    "ceb": "Makaapil ang aplikante nga 60 anyos pataas kung makahimo pa sila sa trabaho ug dili sila mobuhat og delikado nga trabaho.",
}
# Reminder only, not a rule: the chat asks if anyone in the household is pregnant or a PWD, not
# whether the applicant is (DOLE Region VII validation form, Dec 2026).
_FIT_CERT = {
    "en": "If you are 60 or older, pregnant or a person with disability, bring a medical certificate (fit to work). Please confirm with DOLE before applying.",
    "fil": "Kung kayo ay 60 taong gulang pataas, buntis o may kapansanan, magdala ng medical certificate (fit to work). Kumpirmahin muna sa DOLE bago mag-apply.",
    "ceb": "Kung ikaw 60 anyos pataas, mabdos o adunay kakulangan, pagdala og medical certificate (fit to work). Kumpirmaha una sa DOLE sa dili pa moaplay.",
}
_FIT_YOUNG = {
    "en": "Applicants aged 60 or older need to show they are fit to work.",
    "fil": "Ang aplikanteng 60 taong gulang pataas ay kailangang magpakitang kaya pa nilang magtrabaho.",
    "ceb": "Ang aplikante nga 60 anyos pataas kinahanglan mopakita nga makahimo pa sila sa trabaho.",
}
_IN = {"en": "so you meet this.", "fil": "kaya pasok kayo rito.", "ceb": "busa pasok ka niini."}
_OUT = {"en": "so you don't meet this yet.", "fil": "kaya hindi pa kayo pasok rito.", "ceb": "busa dili pa ka pasok niini."}


def _both(intro: dict, detail: dict, ok: bool) -> dict:
    """{lang: "<what the program looks for>" + new line + "<the answer>, <so you meet it / not yet>"}:
    two lines, easier to read."""
    end = _IN if ok else _OUT
    return {l: intro[l] + "\n" + f"{detail[l]}, {end[l]}" for l in ("en", "fil", "ceb")}


PLAIN = {
    "income_below": _both(_LOW, {
        "en": "Your household's income per person (₱{pc} a month) is below the poverty line of ₱{line}",
        "fil": "Ang kita kada tao sa inyong pamilya (₱{pc} kada buwan) ay mas mababa sa poverty line na ₱{line}",
        "ceb": "Ang kita matag tawo sa inyong pamilya (₱{pc} kada bulan) ubos sa poverty line nga ₱{line}",
    }, True),
    "income_near": _both(_LOW, {
        "en": "Your household's income per person (₱{pc} a month) is close to the poverty line of ₱{line}",
        "fil": "Ang kita kada tao sa inyong pamilya (₱{pc} kada buwan) ay malapit sa poverty line na ₱{line}",
        "ceb": "Ang kita matag tawo sa inyong pamilya (₱{pc} kada bulan) duol sa poverty line nga ₱{line}",
    }, True),
    "income_above": _both(_LOW, {
        "en": "Your household's income per person (₱{pc} a month) is above the poverty line of ₱{line}, and you didn't report an emergency, a disability or being a solo parent",
        "fil": "Ang kita kada tao sa inyong pamilya (₱{pc} kada buwan) ay mas mataas sa poverty line na ₱{line}, at walang naiulat na emergency, kapansanan o pagiging solo parent",
        "ceb": "Ang kita matag tawo sa inyong pamilya (₱{pc} kada bulan) taas sa poverty line nga ₱{line}, ug walay gitaho nga emerhensya, kakulangan o pagka-solo parent",
    }, False),
    "crisis": _both(_LOW, {
        "en": "Your family is going through an emergency right now ({v})",
        "fil": "May kinakaharap na emergency ang inyong pamilya ngayon ({v})",
        "ceb": "Adunay emerhensya nga giagian sa inyong pamilya karon ({v})",
    }, True),
    "low_pwd": _both(_LOW, {
        "en": "Someone in your household has a disability",
        "fil": "May miyembro ng inyong pamilya na may kapansanan",
        "ceb": "Adunay miyembro sa inyong pamilya nga may kakulangan",
    }, True),
    "low_solo": _both(_LOW, {"en": "You are a solo parent", "fil": "Kayo ay solo parent", "ceb": "Solo parent ka"}, True),
    "kids": _both(_KIDS, {"en": "You have children aged 0 to 18", "fil": "May anak kayong 0 hanggang 18 taong gulang", "ceb": "Naa kay anak nga 0 hangtod 18 anyos"}, True),
    "pregnant": _both(_KIDS, {"en": "Someone in your household is pregnant", "fil": "May buntis sa inyong pamilya", "ceb": "Naay mabdos sa inyong pamilya"}, True),
    "no_kids": _both(_KIDS, {
        "en": "There are no children aged 0 to 18 or pregnant members in your household",
        "fil": "Walang anak na 0 hanggang 18 taong gulang o buntis sa inyong pamilya",
        "ceb": "Walay anak nga 0 hangtod 18 anyos o mabdos sa inyong pamilya",
    }, False),
    "solo": _both(_SOLO, {"en": "You said you are a solo parent", "fil": "Sinabi ninyong kayo ay solo parent", "ceb": "Giingon nimo nga solo parent ka"}, True),
    "no_solo": _both(_SOLO, {"en": "You said you are not a solo parent", "fil": "Sinabi ninyong hindi kayo solo parent", "ceb": "Giingon nimo nga dili ka solo parent"}, False),
    "pwd": _both(_PWD, {"en": "Someone in your household has a disability", "fil": "May miyembro ng inyong pamilya na may kapansanan", "ceb": "Adunay miyembro sa inyong pamilya nga may kakulangan"}, True),
    "no_pwd": _both(_PWD, {"en": "No one in your household has a disability", "fil": "Walang miyembro ng inyong pamilya na may kapansanan", "ceb": "Walay miyembro sa inyong pamilya nga may kakulangan"}, False),
    "senior": _both(_SENIOR, {"en": "Someone in your household is 60 or older", "fil": "May miyembro ng inyong pamilya na 60 taong gulang pataas", "ceb": "Adunay miyembro sa inyong pamilya nga 60 anyos pataas"}, True),
    "no_senior": _both(_SENIOR, {"en": "No one in your household is 60 or older", "fil": "Walang miyembro ng inyong pamilya na 60 taong gulang pataas", "ceb": "Walay miyembro sa inyong pamilya nga 60 anyos pataas"}, False),
    "age_ok": _both(
        {"en": "This program is for ages {n} and up.", "fil": "Para sa edad {n} pataas ang programang ito.", "ceb": "Para kini nga programa sa edad {n} pataas."},
        {"en": "You are {age}", "fil": "{age} taong gulang kayo", "ceb": "{age} anyos ka"}, True),
    "age_low": _both(
        {"en": "This program is only for ages {n} and up.", "fil": "Para lang sa edad {n} pataas ang programang ito.", "ceb": "Para ra kini nga programa sa edad {n} pataas."},
        {"en": "You are {age}", "fil": "{age} taong gulang kayo", "ceb": "{age} anyos ka"}, False),
    "work_ok": _both(_WORK, {"en": "Your answer was: {v}", "fil": "Ang sagot ninyo ay: {v}", "ceb": "Ang imong tubag: {v}"}, True),
    "work_no": _both(_WORK, {"en": "Your answer was: {v}", "fil": "Ang sagot ninyo ay: {v}", "ceb": "Ang imong tubag: {v}"}, False),
    "fit": _both(_FIT, {"en": "You said you can do this kind of work", "fil": "Sinabi ninyong kaya ninyo ito", "ceb": "Giingon nimo nga kaya nimo kini"}, True),
    "not_fit": _both(_FIT, {"en": "You said you can't do this kind of work", "fil": "Sinabi ninyong hindi ninyo ito kaya", "ceb": "Giingon nimo nga dili nimo kini kaya"}, False),
    "fit_young": _both(_FIT_YOUNG, {"en": "You are {age}", "fil": "{age} taong gulang kayo", "ceb": "{age} anyos ka"}, True),
}
for _key in ("fit", "not_fit", "fit_young"):
    PLAIN[_key] = {_l: PLAIN[_key][_l] + "\n" + _FIT_CERT[_l] for _l in _FIT_CERT}


def _plain_rule(attr: str, op: str, threshold: str, ok: bool, profile: dict, lang: str) -> str | None:
    """One plain sentence for a checked rule, or None to use the generic wording."""
    def say(key: str, **v) -> str:
        return PLAIN[key][lang].format(**v)

    yes_no = {"is_solo_parent": ("solo", "no_solo"), "has_pwd": ("pwd", "no_pwd"),
              "is_pwd": ("pwd", "no_pwd"), "has_senior_member": ("senior", "no_senior"), "physically_fit_for_assigned_task": ("fit", "not_fit")}
    if attr == "is_indigent_or_vulnerable":
        pc = profile.get("per_capita_income")
        money = {"pc": f"{pc:,.0f}" if pc is not None else "?", "line": f"{POVERTY_THRESHOLD_MONTHLY:,}"}
        if not ok:
            return say("income_above", **money) if pc is not None else None
        # The first reason that applies (income first, as the rule checks it).
        if pc is not None and pc <= POVERTY_THRESHOLD_MONTHLY:
            return say("income_below", **money)
        if pc is not None and pc <= POVERTY_THRESHOLD_MONTHLY * 1.5:
            return say("income_near", **money)
        if profile.get("has_crisis"):
            return say("crisis", v=value_label(profile.get("crisis_type"), lang))
        if profile.get("has_pwd"):
            return say("low_pwd")
        if profile.get("is_solo_parent"):
            return say("low_solo")
        return None
    if attr == "has_member_age_0_18_or_pregnant":
        if not ok:
            return say("no_kids")
        return say("kids") if profile.get("has_children_0_18") else say("pregnant")
    if attr == "physically_fit_for_assigned_task" and ok and profile.get("age") is not None and profile["age"] < 60:
        return say("fit_young", age=int(profile["age"]))
    if attr in yes_no and _as_bool(threshold) is True and op.strip() in ("=", "=="):
        good, bad = yes_no[attr]
        return say(good if ok else bad)
    if attr == "age" and op.strip() in (">=", ">") and profile.get("age") is not None:
        n = _num(threshold)
        if n is None:
            return None
        return say("age_ok" if ok else "age_low", age=int(profile["age"]), n=int(n + (1 if op.strip() == ">" else 0)))
    if attr == "employment_status" and profile.get("employment_status"):
        return say("work_ok" if ok else "work_no", v=value_label(profile["employment_status"], lang))
    return None


def evaluate_program(program: dict, criteria: list[dict], profile: dict, lang: str = "en") -> dict:
    lang = _lang(lang)
    results = []
    for c in criteria:
        attr = c["attribute"]
        label = attribute_label(attr, lang)
        requirement = _fmt_requirement(attr, c["operator"], c["threshold_value"], lang)
        note = _rule_note(attr, program.get("program_name", ""), lang)
        if attr not in profile and note:
            results.append({"attribute": attr, "label": label, "status": "pass", "actual": None, "requirement": requirement,
                            "explanation": "", "note": note})
            continue
        if attr not in profile:
            results.append({"attribute": attr, "label": label, "status": "unknown", "actual": None, "requirement": requirement,
                            "explanation": RULE_TEXT["unknown"][lang], "note": OFFICE_NOTES.get(attr, {}).get(lang)})
            continue
        ok = compare(profile[attr], c["operator"], c["threshold_value"])
        actual = _fmt(attr, profile[attr], lang)
        plain = _plain_rule(attr, c["operator"], c["threshold_value"], ok, profile, lang)
        if ok:
            results.append({"attribute": attr, "label": label, "status": "pass", "actual": actual, "requirement": requirement,
                            "explanation": plain or RULE_TEXT["pass"][lang].format(a=actual, r=requirement)})
        else:
            results.append({"attribute": attr, "label": label, "status": "fail", "actual": actual, "requirement": requirement,
                            "explanation": plain or RULE_TEXT["fail"][lang].format(a=actual, r=requirement)})

    # Counted, not weighted: "meets 3 of 4 requirements" always agrees with the verdict
    # (one unmet requirement means "not qualified"), unlike the old weighted percentage.
    met = sum(1 for r in results if r["status"] == "pass")
    to_verify = sum(1 for r in results if r["status"] == "unknown")
    if not criteria:
        status = "partial"
    else:
        if any(r["status"] == "fail" for r in results):
            status = "not_qualified"
        elif any(r["status"] == "unknown" for r in results):
            status = "partial"
        else:
            status = "qualified"
    return {
        "program_id": str(program["program_id"]),
        "program_name": program["program_name"],
        "agency": program["agency"],
        "scope": program["scope"],
        "status": status,
        "summary": program_summary(status, results, lang, program.get("program_name", "")) if criteria else "",
        "requirements_met": met,
        "requirements_total": len(results),
        "requirements_to_verify": to_verify,
        "criteria": results,
    }


# One plain sentence per program, shown before the details (2nd consultation: "explain it like
# you're explaining to a 10-year-old why they qualify or not").
SUMMARY_TEXT = {
    "selected_qualified": {
        "en": "Good news! Your household fits what this program looks for. You don't sign up for it yourself: DSWD selects the households. Ask the office if yours is listed or can be assessed.",
        "fil": "Magandang balita! Pasok ang inyong pamilya sa hinahanap ng programang ito. Hindi ito sinasalihan nang kusa: DSWD ang pumipili ng mga pamilya. Itanong sa opisina kung nakalista na kayo o kung maaari kayong masuri.",
        "ceb": "Maayong balita! Pasok ang inyong pamilya sa gipangita niining programa. Dili ka mismo ang mopalista: DSWD ang mopili sa mga pamilya. Pangutana sa opisina kung nalista na ba mo o kung masusi ba mo.",
    },
    "selected_partial": {
        "en": "So far so good: nothing you told us rules you out. You don't sign up for this program yourself: DSWD selects the households and still has to check {things}. Ask the office if yours is listed or can be assessed.",
        "fil": "Sa ngayon, walang sagot ninyo na hindi pasok. Hindi ito sinasalihan nang kusa: DSWD ang pumipili ng mga pamilya at kailangan pa nitong suriin ang {things}. Itanong sa opisina kung nakalista na kayo o kung maaari kayong masuri.",
        "ceb": "Sa pagkakaron, walay tubag nimo nga dili pasok. Dili ka mismo ang mopalista: DSWD ang mopili sa mga pamilya ug kinahanglan pa niini susihon ang {things}. Pangutana sa opisina kung nalista na ba mo o kung masusi ba mo.",
    },
    "qualified": {
        "en": "Good news! Your household meets everything this program asks for, so you can apply. Bring the documents listed below.",
        "fil": "Magandang balita! Natugunan ng inyong pamilya ang lahat ng hinihingi ng programang ito, kaya maaari kayong mag-apply. Dalhin ang mga dokumento sa ibaba.",
        "ceb": "Maayong balita! Natuman sa inyong pamilya ang tanan nga gipangayo niining programa, busa makaaplay ka. Dad-a ang mga dokumento sa ubos.",
    },
    "partial": {
        "en": "So far so good: nothing you told us rules you out. The office still has to check {things}. Bring the documents below so they can.",
        "fil": "Sa ngayon, walang sagot ninyo na hindi pasok. Kailangan pang suriin ng opisina ang {things}. Dalhin ang mga dokumento sa ibaba.",
        "ceb": "Sa pagkakaron, walay tubag nimo nga dili pasok. Kinahanglan pa susihon sa opisina ang {things}. Dad-a ang mga dokumento sa ubos.",
    },
    # A yes/no rule ("only for households with a senior") and a value rule ("income per person
    # ₱2,790 or less") read differently, so each has its own sentence.
    "not_yes": {
        "en": "This program is not for you right now. It is only for households where this is true: “{label}”. You answered no.",
        "fil": "Hindi pa para sa inyo ang programang ito ngayon. Para lang ito sa pamilyang totoo ito: “{label}”. Hindi ang sagot ninyo.",
        "ceb": "Dili pa para nimo kini nga programa karon. Para lang kini sa pamilya nga tinuod kini: “{label}”. Dili ang imong tubag.",
    },
    "not_no": {
        "en": "This program is not for you right now. It is only for households where this is not true: “{label}”. You answered yes.",
        "fil": "Hindi pa para sa inyo ang programang ito ngayon. Para lang ito sa pamilyang hindi totoo ito: “{label}”. Oo ang sagot ninyo.",
        "ceb": "Dili pa para nimo kini nga programa karon. Para lang kini sa pamilya nga dili tinuod kini: “{label}”. Oo ang imong tubag.",
    },
    "not_value": {
        "en": "This program is not for you right now. “{label}” must be {needs}, but yours is {yours}.",
        "fil": "Hindi pa para sa inyo ang programang ito ngayon. Ang “{label}” ay dapat {needs}, pero ang sa inyo ay {yours}.",
        "ceb": "Dili pa para nimo kini nga programa karon. Ang “{label}” kinahanglan {needs}, apan ang imo kay {yours}.",
    },
    "and_more": {"en": " (and {n} more)", "fil": " (at {n} pa)", "ceb": " (ug {n} pa)"},
}


def program_summary(status: str, criteria: list[dict], lang: str, program_name: str = "") -> str:
    prefix = "selected_" if re.search(r"pantawid|4ps", program_name, re.I) else ""
    if status == "qualified":
        return SUMMARY_TEXT[prefix + "qualified"][lang]
    if status == "partial":
        things = ", ".join(f"“{c['label']}”" for c in criteria if c["status"] == "unknown") or "—"
        return SUMMARY_TEXT[prefix + "partial"][lang].format(things=things)
    failed = [c for c in criteria if c["status"] == "fail"]
    first = failed[0]
    if first["requirement"] == RULE_TEXT["yes"][lang]:
        text = SUMMARY_TEXT["not_yes"][lang].format(label=first["label"])
    elif first["requirement"] == RULE_TEXT["no"][lang]:
        text = SUMMARY_TEXT["not_no"][lang].format(label=first["label"])
    else:
        text = SUMMARY_TEXT["not_value"][lang].format(label=first["label"], needs=first["requirement"], yours=first["actual"])
    if len(failed) > 1:
        text = text[:-1] + SUMMARY_TEXT["and_more"][lang].format(n=len(failed) - 1) + "."
    return text


STATUS_ORDER = {"qualified": 0, "partial": 1, "not_qualified": 2}


def rank_programs(evaluations: list[dict]) -> list[dict]:
    return sorted(evaluations, key=lambda e: (STATUS_ORDER[e["status"]], -(e["requirements_met"] / (e["requirements_total"] or 1))))


def today_iso() -> str:
    return date.today().isoformat()


def document_situation(entities: dict) -> set[str]:
    """Conditions a document can be limited to that apply to this citizen: their crisis, the help
    they need, and "senior" when the applicant is 60 or older."""
    situation = {v for v in (entities.get("crisis_type"), entities.get("help_needed")) if v}
    age = _num(entities.get("age"))
    if age is not None and age >= 60:
        situation.add("senior")
    return situation
