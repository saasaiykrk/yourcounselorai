"""Small coloured drawings for the Handwritten format: <doodle name="bulb" size="44">. All drawn for this skill."""
RAY = '<g stroke="#F5B82E" stroke-width="3">%s</g>'
DOODLES = {
    "bulb": ("60 66", RAY%'<path d="M30 3v6M9 11l5 5M51 11l-5 5M3 31h6M51 31h6"/>'+'<path d="M30 14c-10 0-16 7-16 16 0 7 5 10 7 16h18c2-6 7-9 7-16 0-9-6-16-16-16Z" fill="#FFD84D"/><path d="M22 47h16v6q0 6-8 6t-8-6Z" fill="#C9D3E8"/><path d="M22 52h16M25 32l3 4 2-4 2 4 3-4M28 36v9M32 36v9" stroke-width="1.7"/>'),
    "target": ("70 66", '<circle cx="31" cy="37" r="25" fill="#F0525B"/><circle cx="31" cy="37" r="17" fill="#fff"/><circle cx="31" cy="37" r="9" fill="#F0525B"/><path d="M31 37L58 11" stroke-width="3"/><path d="M52 16l1-9 7-5v8l8 1-6 7Z" fill="#5AA9F5"/>'),
    "mic": ("70 84", RAY%'<path d="M8 12l6 5M5 28h7M62 12l-6 5M65 28h-7"/>'+'<rect x="23" y="6" width="24" height="40" rx="12" fill="#8CC4FA"/><path d="M23 19h12M23 28h12M47 19h-6M47 28h-6"/><path d="M15 34c0 27 40 27 40 0M35 55v16M22 74q13-6 26 0Z" /><path d="M20 77q15-9 30 0Z" fill="#F49AB8"/>'),
    "mountain": ("92 72", '<path d="M4 66L32 28l12 15L58 14l30 52Z" fill="#8FC7F2"/><path d="M24 39l8-11 8 10-6 4-4-3ZM50 31l8-17 9 16-6 5-4-5Z" fill="#fff"/><path d="M58 14V2l16 5-16 6" fill="#F0525B"/><path d="M4 66q42 6 84 0" stroke="#58B368" stroke-width="4"/>'),
    "brain": ("70 62", '<path d="M34 9c-5-6-15-4-16 3-8 1-11 9-7 15-6 5-3 15 4 16 2 8 13 10 19 4Z" fill="#F9A8C4"/><path d="M36 9c5-6 15-4 16 3 8 1 11 9 7 15 6 5 3 15-4 16-2 8-13 10-19 4Z" fill="#8CC4FA"/><path d="M35 8v41M18 13q5 0 6 5M11 27q6-3 10 1M15 43q1-7 8-7M52 13q-5 0-6 5M59 27q-6-3-10 1M55 43q-1-7-8-7" stroke-width="1.8"/>'),
    "heart": ("78 58", '<path d="M38 53C10 34 7 24 10 15 15 3 32 4 38 17 44 4 61 3 66 15c3 9 0 19-28 38Z" fill="#F77F8E"/><path d="M2 31h20l5-11 8 22 7-17 4 6h30" stroke-width="2.6"/>'),
    "person": ("96 104", RAY%'<path d="M8 20l7 5M4 38h8M88 20l-7 5M92 38h-8"/>'+'<path d="M20 100c0-24 10-32 28-32s28 8 28 32Z" fill="#6FA8F5"/><path d="M40 66v8l8 8 8-8v-8" fill="#F6C9A4"/><circle cx="48" cy="42" r="23" fill="#F6C9A4"/><path d="M24 42c-3-20 9-30 25-30 17 0 26 11 23 30-3-9-7-13-13-15-9 5-22 5-30 3-2 3-4 7-5 12Z" fill="#3A3150"/><path d="M39 43v3M57 43v3" stroke-width="3.4"/><path d="M41 54q3-3 6 0t7 0"/><path d="M75 47q5 7 0 9-5-2 0-9Z" fill="#8CC4FA" stroke-width="1.6"/>'),
    "water": ("62 58", '<path d="M10 20h34l-4 34H14Z" fill="#BFE3FB"/><path d="M12 31q8-5 15 0t15 0" /><path d="M30 20L38 4h9"/>'),
    "book": ("70 54", '<path d="M35 14C27 6 14 6 5 9v36c9-3 22-3 30 5 8-8 21-8 30-5V9c-9-3-22-3-30 5Z" fill="#fff"/><path d="M35 14v36"/><path d="M12 18q9-2 16 3M12 27q9-2 16 3M42 21q7-5 16-3M42 30q7-5 16-3" stroke="#5AA9F5"/>'),
    "clock": ("58 60", '<circle cx="29" cy="32" r="23" fill="#FFE9A6"/><path d="M29 18v14l9 6" stroke-width="3"/><path d="M9 12l7-7M49 12l-7-7M14 50l-5 6M44 50l5 6"/>'),
    "star": ("50 48", '<path d="M25 4l6 14 15 1-12 10 4 15-13-8-13 8 4-15L4 19l15-1Z" fill="#FFD84D"/>'),
    "chat": ("72 56", '<path d="M6 6h38q5 0 5 5v15q0 5-5 5H22l-9 9v-9H6q-4 0-4-5V11q0-5 4-5Z" fill="#B9E8C4"/><path d="M34 37v4q0 4 4 4h14l8 8v-8h4q5 0 5-4V26q0-4-5-4h-9" fill="#8CC4FA"/><path d="M12 15h26M12 22h18" stroke-width="1.8"/>'),
    "laptop": ("78 56", '<rect x="14" y="5" width="50" height="34" rx="4" fill="#BFE3FB"/><path d="M4 47h70l-6-8H10Z" fill="#C9D3E8"/><path d="M23 29l8-8 7 6 13-13" stroke="#F0525B" stroke-width="3"/>'),
    "plant": ("56 66", '<path d="M28 42V20" stroke-width="2.8"/><path d="M28 30C14 32 7 24 7 12c13 0 21 6 21 18ZM28 24c0-12 8-18 20-18 1 12-7 19-20 18Z" fill="#7CD08F"/><path d="M13 42h30l-4 20H17Z" fill="#F7B27A"/>'),
    "moon": ("60 58", '<path d="M40 44C20 46 11 27 24 8 5 11 0 32 11 45c10 12 29 11 36-4-2 2-4 3-7 3Z" fill="#FFE27A"/><path d="M42 9l2 6 6 2-6 2-2 6-2-6-6-2 6-2Z" fill="#fff"/><path d="M52 29v6M49 32h6" stroke-width="1.8"/>'),
    "coins": ("66 58", '<path d="M6 36v12c0 9 34 9 34 0V36" fill="#FFD84D"/><ellipse cx="23" cy="36" rx="17" ry="7" fill="#FFE99A"/><path d="M6 42c0 9 34 9 34 0" /><circle cx="46" cy="19" r="15" fill="#FFD84D"/><path d="M41 12h11M41 17h11M43 12c9 0 9 9 0 9l7 7" stroke-width="2"/>'),
    "people": ("84 60", '<circle cx="26" cy="17" r="11" fill="#F6C9A4"/><circle cx="58" cy="17" r="11" fill="#E8B48C"/><path d="M6 56c0-18 8-24 20-24s20 6 20 24Z" fill="#8CC4FA"/><path d="M46 56c0-9-2-15-5-19 4-3 10-5 17-5 12 0 20 6 20 24Z" fill="#F49AB8"/><path d="M22 20q4 4 8 0M54 20q4 4 8 0" stroke-width="1.8"/>'),
    "warning": ("66 60", '<path d="M33 5L62 54H4Z" fill="#FFD84D"/><path d="M33 22v15" stroke-width="4"/><path d="M33 45v1" stroke-width="5"/>'),
}


def doodle(name, size, css=""):
    box, body = DOODLES[name]
    return f'<svg class="doo" style="{css}" width="{size}" viewBox="0 0 {box}" fill="none" stroke="#1B2560" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
