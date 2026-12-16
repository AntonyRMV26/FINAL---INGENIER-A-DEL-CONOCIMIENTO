import re, unicodedata
import jiwer
from num2words import num2words

def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFC", t.lower())
    t = re.sub(r"(\d+)[.,](\d+)",
               lambda m: f" {num2words(int(m.group(1)), lang='es')} punto "
                         f"{num2words(int(m.group(2)), lang='es')} ", t)
    t = re.sub(r"\d+", lambda m: " " + num2words(int(m.group()), lang="es") + " ", t)
    t = re.sub(r"[^\w\sáéíóúüñ]", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def wer(refs, hyps):
    pares = [(normalizar(r), normalizar(h)) for r, h in zip(refs, hyps)]
    pares = [(r, h) for r, h in pares if r]
    return jiwer.wer([r for r, _ in pares], [h for _, h in pares])
