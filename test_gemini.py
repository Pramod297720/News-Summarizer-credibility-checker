from translation_utils import translate_text

text_ne = "नेपाल सरकारले नयाँ नीति ल्याएको छ।"
text_en = "The government introduced a new policy."

print("NE -> EN:", translate_text(text_ne, target="en", source="ne"))
print("EN -> NE:", translate_text(text_en, target="ne", source="en"))


