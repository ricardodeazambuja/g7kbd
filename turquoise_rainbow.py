from g7kbd import AWELC, find_device, MODE_MORPH

# ==========================================
# TURQUOISE DOMINANT RAINBOW
# ==========================================

PALETTE = [
    0xFF0000,  # Rouge
    0xFFA500,  # Orange
    0xFFFF00,  # Jaune
    0x008000,  # Vert
    0x40E0D0,  # Bleu turquoise
    0x0000FF,  # Bleu
    0x800080,  # Violet
]

TURQUOISE = 0x40E0D0

# Durée du turquoise nettement supérieure
OTHER_DURATION = 1200
TURQUOISE_DURATION = 9000

TEMPO = 0xFA

# Ne pas écrire dans la mémoire flash.
# systemd réappliquera le thème au démarrage.
SAVE = False


def main():
    device = find_device()

    if not device:
        raise RuntimeError("Contrôleur Alienware introuvable.")

    with AWELC(device) as dev:
        info = dev.get_info()
        zones = info["zones"]

        zone_actions = {}

        for zone in range(zones):
            shift = zone % len(PALETTE)

            colors = (
                PALETTE[-shift:] + PALETTE[:-shift]
                if shift else PALETTE.copy()
            )

            actions = []

            for color in colors:
                duration = (
                    TURQUOISE_DURATION
                    if color == TURQUOISE
                    else OTHER_DURATION
                )

                actions.append(
                    (MODE_MORPH, duration, TEMPO, color)
                )

            # Le contrôleur accepte au maximum 7 actions par zone.
            if len(actions) > 7:
                raise ValueError("Nombre d'actions supérieur à 7.")

            zone_actions[zone] = actions

        dev.apply(zone_actions, save=SAVE)
        
        # Luminosité maximale sur les 16 zones
        dev.dim(0, list(range(zones)))

        print("Luminosité du clavier : 100 %")
        print("Turquoise Dominant Rainbow activé !")
        print(f"Firmware : {info['firmware']}")
        print(f"Zones : {zones}")
        print(f"Nombre d'actions par zone : {len(actions)}")


if __name__ == "__main__":
    main()
