import base64
import hashlib
import json
import math
from datetime import date
from pathlib import Path

MORSE = dict(zip("abcdefghijklmnopqrstuvwxyz",
    ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..".split()))


def roman(n):
    out = ""
    for value, symbol in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                          (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        count, n = divmod(n, value)
        out += symbol * count
    return out


def caesar(text):
    return "".join(chr((ord(c) - 97 + 5) % 26 + 97) if c.isalpha() else c for c in text)


SKILLS = {
    "reverse_words": ("Reverse the order of words in: {}", lambda t: " ".join(t.split()[::-1]),
                      ["green tea tastes good", "we ship code every friday"]),
    "caesar": ("Apply a Caesar cipher with shift 5 to: {}", caesar, ["planet", "keyboard"]),
    "sha256": ("Compute the SHA-256 hash of the text: {}", lambda t: hashlib.sha256(t.encode()).hexdigest(),
               ["render", "daytona"]),
    "vowels": ("Count the vowels in: {}", lambda t: str(sum(c in "aeiou" for c in t)),
               ["sandboxes keep servers safe", "autonomous agents write their own tools"]),
    "base64": ("Encode this text in Base64: {}", lambda t: base64.b64encode(t.encode()).decode(),
               ["hello world", "open source"]),
    "binary": ("Convert the decimal number {} to binary", lambda t: bin(int(t))[2:], ["1234", "9876"]),
    "roman": ("Convert the number {} to Roman numerals", lambda t: roman(int(t)), ["1987", "2444"]),
    "morse": ("Convert to Morse code: {}", lambda t: " ".join(MORSE[c] for c in t), ["code", "python"]),
    "digit_sum": ("Find the sum of the digits of {}", lambda t: str(sum(map(int, t))),
                  ["987654321987", "4083729156"]),
    "gcd": ("Find the greatest common divisor of {}", lambda t: str(math.gcd(*map(int, t.split(" and ")))),
            ["1071 and 462", "123456 and 7890"]),
    "acronym": ("Make an uppercase acronym from the first letter of each word in: {}",
                lambda t: "".join(w[0] for w in t.split()).upper(),
                ["large language model", "very high speed integrated circuit"]),
    "days_between": ("How many days are there between {}?",
                     lambda t: str((date.fromisoformat(t.split(" and ")[1]) - date.fromisoformat(t.split(" and ")[0])).days),
                     ["2026-01-15 and 2026-08-16", "2025-03-01 and 2026-12-27"]),
}

tasks = [
    {"id": f"{skill}_{i + 1}", "skill": skill, "round": i + 1,
     "prompt": template.format(inputs[i]), "expected": solve(inputs[i])}
    for i in range(2)
    for skill, (template, solve, inputs) in SKILLS.items()
]

path = Path(__file__).with_name("tasks.json")
path.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
print("Tasks written:", len(tasks))