# Session Plasma et services système du bureau : tout ce qui ne dépend pas de la machine.
import subprocess

from decman import File, Module, prg
from decman.plugins import flatpak, pacman, systemd, aur

from base import USER


PRINTER = "Brother_MFC-J5740DW"


class Desktop(Module):
    def __init__(self) -> None:
        super().__init__("desktop")

    @pacman.packages
    def pacman_packages(self) -> set[str]:
        return {
            # plasma-meta tire plasma-login-manager, plasma-firewall et kwallet-pam, mais pas les
            # applications que NixOS installait avec Plasma.
            "plasma-meta", "ark", "dolphin", "dolphin-plugins", "elisa", "gwenview", "okular",
            "kate", "konsole", "khelpcenter", "kwalletmanager", "kdegraphics-thumbnailers",
            "ffmpegthumbs", "kio-admin", "kio-extras", "partitionmanager", "kdeconnect",
            "kitty", "wl-clipboard",
            # Fournisseurs à choisir, sinon pacman pose la question : backend multimédia de Qt, et
            # langues de l'OCR de Spectacle (le choix par défaut serait l'afrikaans).
            "qt6-multimedia-ffmpeg", "tesseract-data-eng", "tesseract-data-fra",
            "pipewire-alsa", "pipewire-pulse", "pipewire-jack", "wireplumber", "rtkit",  # jack : sinon pacman propose jack2
            "headsetcontrol",  # casque Logitech PRO X 2 : `headsetcontrol -i 0` coupe sa mise en veille
            "ttf-dejavu", "ttf-liberation", "noto-fonts", "noto-fonts-emoji",
            "ttf-jetbrains-mono-nerd", "ttf-fira-sans", "ttf-montserrat", "ttf-opensans",
            # CV en LaTeX (xelatex via latexmk) : babel français, Fira Code par nom de fichier, et
            # fontsrecommended pour pzdr, que hyperref charge toujours sous XeTeX.
            "texlive-xetex", "texlive-latexextra", "texlive-langfrench", "texlive-binextra",
            "texlive-fontsrecommended", "ttf-fira-code",
            "bluez", "bluez-utils", "cups", "fwupd",
            "docker", "docker-buildx", "tailscale", "ufw", "flatpak",
            "usbmuxd", "libimobiledevice", "ifuse",  # iPhone
            # VM (virt-manager) : dnsmasq pour le réseau NAT « default », swtpm pour un TPM virtuel
            "libvirt", "qemu-desktop", "virt-manager", "virtiofsd", "swtpm", "edk2-ovmf", "dnsmasq",
            "pam-u2f", "yubikey-manager",  # YubiKey Bio au verrouillage ; ykman pour enrôler les empreintes
            # Position pour le thème sombre la nuit (knighttimed, via Qt Positioning) ; sans GeoClue,
            # la position automatique échoue (« The name is not activatable »). Sans agent GeoClue,
            # comme sous Plasma, toute appli obtient la position.
            "geoclue",
            "earlyoom",
        }

    @aur.packages
    def aur_packages(self) -> set[str]:
        return {
            "ttf-ms-fonts",
        }

    @flatpak.packages
    def flatpak_packages(self) -> set[str]:
        # La branche beta se pose à la main (README, « Après la première connexion ») : decman ne gère ni remotes ni branches.
        return {"com.prusa3d.PrusaSlicer", "org.fkoehler.KTailctl", "com.rustdesk.RustDesk"}

    @systemd.units
    def units(self) -> set[str]:
        return {
            "plasmalogin.service", "bluetooth.service", "cups.socket",
            "docker.socket", "tailscaled.service", "ufw.service", "libvirtd.socket",
            # Métadonnées seulement : les firmwares s'installent à la main (fwupdmgr update).
            "fwupd-refresh.timer", "flatpak-update.timer",
            "earlyoom.service",
        }

    def files(self) -> dict[str, File]:
        return {
            "/etc/plasmalogin.conf.d/autologin.conf": File(
                content=f"[Autologin]\nUser={USER}\nSession=plasma\n"
            ),
            # YubiKey Bio au verrouillage, derrière le KVM. Le mapping (pamu2fcfg,
            # origine commune pam://gab) ne contient qu'un handle et une clé publique.
            "/etc/u2f_mappings": File(source_file="./files/desktop/u2f_mappings"),
            # Méthode « clé » du verrou de Plasma (YubiKey Bio) : voir le fichier.
            "/etc/pam.d/kde-u2f": File(source_file="./files/desktop/kde-u2f"),
            # Demandes d'administration (polkit) validées d'un doigt sur la clé : voir le fichier.
            "/etc/pam.d/polkit-1": File(source_file="./files/desktop/polkit-1"),
            "/usr/local/bin/u2f-wait-key": File(
                source_file="./files/desktop/u2f-wait-key", permissions=0o755
            ),
            # Au réveil derrière le KVM, la clé bloque le réveil de toute la machine : voir le fichier.
            "/usr/lib/systemd/system-sleep/yubikey-port-off": File(
                source_file="./files/desktop/yubikey-port-off", permissions=0o755
            ),
            # Au réveil, la clé peut revenir bloquée derrière le KVM : la débrancher par logiciel.
            "/usr/lib/systemd/system-sleep/yubikey-revive": File(
                source_file="./files/desktop/yubikey-revive", permissions=0o755
            ),
            # rp_filter lâche pour l'exit node Tailscale : voir le fichier.
            "/etc/ufw/sysctl.conf": File(source_file="./files/desktop/ufw-sysctl.conf"),
            # Docker accepte un port publié avant les chaînes ufw : un -p 8080:80 serait ouvert au
            # LAN. Les ports publiés n'écoutent que sur localhost, sauf -p 0.0.0.0:8080:80 explicite.
            "/etc/docker/daemon.json": File(content='{"ip": "127.0.0.1"}\n'),
            # Le noyau ne tue qu'après des minutes de thrashing (souris et clavier figés), et
            # systemd-oomd tuerait tout le cgroup kitty, sessions Claude comprises : earlyoom tue
            # un seul processus, de préférence un node ou un navigateur headless. Claude Code
            # s'appelle par sa version (2.1.336) ; [.] car systemd retire les \ de la variable.
            "/etc/default/earlyoom": File(
                content="EARLYOOM_ARGS=\"-r 3600 -m 5 -s 10"
                " --prefer '(^|/)(node|node-MainThread|chromium|chrome|headless_shell)$'"
                " --avoid '(^|/)(init|systemd|sshd|kwin_wayland|plasmashell|Xwayland|kitty|claude|[0-9]+[.][0-9]+[.][0-9]+)$'\"\n"
            ),
            # Compteurs d'I/O par unité utilisateur : le journal note « IO written » à l'arrêt de
            # chacune. Sans eux, ce qu'écrit un processus mort finit dans le compteur de
            # systemd --user, lisible seulement en root et sans nom (~6 To fin 11/2026, dont
            # Baloo pour moitié environ, par déduction).
            # Compteurs seulement, aucune limite. Pris en compte au prochain démarrage de
            # user@<uid>.service (déconnexion complète ou redémarrage).
            "/etc/systemd/system/user@.service.d/io-accounting.conf": File(
                content="[Service]\nDelegate=cpu memory pids io\n"
            ),
            "/etc/systemd/user.conf.d/io-accounting.conf": File(
                content="[Manager]\nDefaultIOAccounting=yes\n"
            ),
            "/etc/systemd/system/flatpak-update.service": File(
                source_file="./files/desktop/flatpak-update.service"
            ),
            "/etc/systemd/system/flatpak-update.timer": File(
                source_file="./files/desktop/flatpak-update.timer"
            ),
        }

    # Aussi appelé au premier run.
    def on_change(self, store) -> None:
        # Docker ne relit daemon.json qu'au démarrage ; try-restart ne démarre pas un daemon arrêté.
        prg(["systemctl", "try-restart", "docker.service"])
        prg(["ufw", "default", "deny", "incoming"])
        prg(["ufw", "default", "allow", "outgoing"])
        prg(["ufw", "--force", "enable"])

    # À chaque run, après on_change : on_change ne voit pas un changement de ce code, seulement des
    # fichiers, paquets et unités. ufw ignore une règle déjà présente ; une règle retirée d'ici
    # reste active, à supprimer à la main (ufw delete).
    def after_update(self, store) -> None:
        for proto in ("tcp", "udp"):
            prg(["ufw", "allow", f"1714:1764/{proto}", "comment", "KDE Connect"])
        # Réseau NAT « default » de libvirt : DHCP et DNS de dnsmasq vers l'hôte, trafic des VM
        # vers l'extérieur. Sans ça, ufw les bloque et une VM n'obtient pas d'IP.
        prg(["ufw", "allow", "in", "on", "virbr0", "comment", "libvirt"])
        prg(["ufw", "route", "allow", "in", "on", "virbr0", "comment", "libvirt"])
        # Imprimante réseau en IPP sans pilote (AirPrint 2.1, IP fixe) : créée si absente, sinon
        # laissée telle quelle. Injoignable (laptop hors de la maison), l'échec n'arrête pas decman
        # et le run suivant réessaie.
        if subprocess.run(["lpstat", "-v", PRINTER], capture_output=True).returncode != 0:
            prg(["lpadmin", "-p", PRINTER, "-E", "-v", "ipp://192.168.0.16/ipp/print", "-m", "everywhere",
                 "-D", "Brother MFC-J5740DW", "-L", "Maison"], check=False)
            prg(["lpadmin", "-d", PRINTER], check=False)
