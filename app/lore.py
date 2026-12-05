"""v1.1 timeline guard: the Company left 50 years ago, so only people 65+ can have lived it as adults."""
import re

ADULT_THEN_OK = {"das"}  # 71 now, 21 and on duty that night
_ERA = r"(?:that night|(?:fifty|50) years ago|when the company left)"

# first-person claims, checked in the speaker's own dialogue
_SELF_ANY = rf"\bI was there\b[^.!?]*\b{_ERA}|\b{_ERA}\b[^.!?]*\bI was there\b"
_SELF = {
    "meera": r"\bI (?:myself )?(?:delivered|carried|ran|took) (?:the|that) letter|\bI was there that night",
    "rafi": r"\bI was (?:the |her |its )?captain|\bI captained|\bI survived (?:the|that) wreck",
    "kalu": r"\bI (?:myself )?pulled (?:a|the|that) (?:body|man)\b|\bI pulled him out",
}
# third-person claims, checked in rumors, ticker events and memory
_ABOUT = (r"\bMeera (?:herself )?(?:delivered|carried) (?:the|that) letter|"
          r"\b(?:Captain )?Rafi (?:was (?:the )?captain of|captained|survived (?:the|that) wreck)|"
          r"\bKalu (?:himself )?pulled (?:a|the|that) body")

# the old letter: a clerk wrote and sent it, Meera's mother only delivered it
_LETTER_ABOUT = (r"\bMeera's mother (?:wrote|sent) (?:the|that) (?:original |old |company )?letter|"
                 r"\bclerk (?:himself |herself )?delivered|"
                 r"\bMeera (?:herself )?(?:wrote|sent|delivered) (?:the|that) (?:original|old|company) letter")
_LETTER_SELF = (r"\bmy (?:mother|ma|amma) (?:wrote|sent) (?:the|that|this) letter|"
                r"\bI (?:myself )?(?:wrote|sent) (?:the|that) (?:(?:original|old|company) letter|letter that made)")

CORRECT = {
    "meera": "A clerk wrote the old letter and her MOTHER delivered it; Meera was not born yet.",
    "rafi": "His FATHER was captain of the Meenakshi; Rafi was 2, asleep at home.",
    "kalu": "He was 10; his FATHER pulled the body out while Kalu held the lamp.",
}


def breaks_timeline(text, speaker=None):
    if re.search(_ABOUT, text, re.I) or re.search(_LETTER_ABOUT, text, re.I):
        return True
    if speaker == "meera" and re.search(_LETTER_SELF, text, re.I):
        return True
    if speaker is None or speaker in ADULT_THEN_OK:
        return False
    pattern = _SELF_ANY + ("|" + _SELF[speaker] if speaker in _SELF else "")
    return re.search(pattern, text, re.I) is not None


def claims_past(text, age, name):
    """For new characters: does the text say they lived the Company night in a way their age forbids?"""
    if age >= 65:
        return False
    if age >= 50 and re.search(r"\b(child|boy|girl|baby|young)\b", text, re.I):
        return False
    who = rf"\b(?:I|he|she|they|{re.escape(name)}) (?:was|were|worked|served|delivered|captained|saw|survived|pulled)\b"
    return re.search(rf"{who}[^.!?]*\b{_ERA}|\b{_ERA}\b[^.!?]*{who}", text, re.I) is not None
