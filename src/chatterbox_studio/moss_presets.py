"""Editable voice design starting points, not guarantees of voice identity."""
from dataclasses import dataclass

@dataclass(frozen=True)
class VoiceDesign:
    label: str
    description: str
    seed: str

MOSS_PRESETS={
    "male_warm_narrator": VoiceDesign("Male: Warm Storyteller",
        "An adult male storyteller with a warm mid-low register, rounded vowels and a steady conversational pace. "
        "Keep consonants clear and let brief pauses follow punctuation. Intimate and down to earth.","1051"),
    "male_radio_announcer": VoiceDesign("Male: Late-Night Radio Host",
        "An adult male announcer with a low, lightly textured baritone and clear diction. "
        "Relaxed late-night radio delivery, understated emphasis, steady breath and no exaggerated announcer boom.","1107"),
    "male_grizzled_guard": VoiceDesign("Male: Grizzled Guard",
        "An older male with a rough low register and short, matter-of-fact delivery. "
        "Mild grit, steady pace, clear words; weary rather than angry. Do not growl over the words.","1143"),
    "male_quick_merchant": VoiceDesign("Male: Quick-Witted Merchant",
        "An adult male character with a bright mid register and an amused conversational tone. "
        "Lively but intelligible, quick responses, small natural rises and understated comic timing.","1181"),
    "female_warm_narrator": VoiceDesign("Female: Warm Storyteller",
        "An adult female storyteller with a warm middle register, soft resonance and unhurried clear articulation. "
        "Hold an even level, use gentle emphasis, and keep pauses short and natural.","2053"),
    "female_radio_host": VoiceDesign("Female: Smoky Night-Shift Host",
        "An adult female late-night radio host with a low, lightly smoky alto, close conversational delivery and precise words. "
        "Understated confidence and an easy pace; no drawn-out breathiness.","2101"),
    "female_steady_commander": VoiceDesign("Female: Steady Commander",
        "An adult female commander with a grounded mid-low register and direct, even pacing. "
        "Firm without shouting, clear consonants, short decisive phrases and a calm sense of urgency.","2153"),
    "female_wry_merchant": VoiceDesign("Female: Wry Market Trader",
        "An adult female with a bright, lightly textured middle register and dry humor. "
        "Spontaneous friendly energy, clean diction, moderate-fast pace and restrained emphasis.","2203"),
}

def matching_moss_preset(description,seed):
    return next((key for key,p in MOSS_PRESETS.items()
                 if (description.strip(),seed.strip())==(p.description,p.seed)),"")
