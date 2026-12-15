from g7kbd import AWELC, find_device, MODE_MORPH

# Turquoise Dominant Rainbow
# Le turquoise revient plus fréquemment que les autres couleurs.

PALETTE = [
    0x40E0D0,  # Turquoise
    0x40E0D0,  # Turquoise
    0x20B2AA,  # Light Sea Green
    0x40E0D0,  # Turquoise
    0x00CED1,  # Dark Turquoise
    0x40E0D0,  # Turquoise
    0x008B8B,  # Dark Cyan
    0x40E0D0,  # Turquoise
    0x0000FF,  # Bleu
    0x800080,  # Violet
    0xFF0000,  # Rouge
    0xFFA500,  # Orange
    0xFFFF00,  # Jaune
    0x008000,  # Vert
]

PERIOD_MS = 2200
TEMPO = 0xFA

# False : application temporaire
# True  : enregistrement dans la mémoire du contrôleur
SAVE = False

device = find_device()

if not device:
    raise SystemExit("Contrôleur Alienware introuvable.")

with AWELC(device) as dev:
    zone_actions = {}

    for zone in range(dev.zone_count()):
        shift = zone % len(PALETTE)

        # Décalage des couleurs entre les zones
        colors = PALETTE[-shift:] + PALETTE[:-shift] if shift else PALETTE

        zone_actions[zone] = [
            (MODE_MORPH, PERIOD_MS, TEMPO, color)
            for color in colors
        ]

    dev.apply(zone_actions, save=SAVE)

    print(f"Turquoise Dominant Rainbow appliqué à {dev.zone_count()} zones.")
    print("Enregistrement permanent :", SAVE)
