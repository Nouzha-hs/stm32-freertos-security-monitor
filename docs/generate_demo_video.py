#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Générateur de vidéo de simulation (MP4 avec audio) pour le projet STM32 + FreeRTOS Security Monitor.
Produit : docs/simulation_demo.mp4
Contenu :
  - Terminal en direct (nominal -> attaque DoS 100% CPU -> retour nominal)
  - Son de buzzer piézoélectrique (2400 Hz pulsé) synchronisé avec l'alerte GPIO PB0
  - Notification d'envoi d'e-mail d'alerte sécurité SMTP + courbe CPU temps réel
"""

import os
import math
import wave
import struct
import subprocess
import tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_MP4 = os.path.join(BASE_DIR, "simulation_demo.mp4")

WIDTH, HEIGHT = 1280, 720
FPS = 30
DURATION_SEC = 14
TOTAL_FRAMES = FPS * DURATION_SEC
SAMPLE_RATE = 44100


def load_font(size: int, bold: bool = False):
    candidates = [
        "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


FONT_MONO = load_font(15, bold=False)
FONT_MONO_BOLD = load_font(15, bold=True)
FONT_TITLE = load_font(20, bold=True)
FONT_UI = load_font(15, bold=False)
FONT_UI_BOLD = load_font(16, bold=True)
FONT_SMALL = load_font(13, bold=False)


def generate_audio_wav(wav_path: str):
    """Génère la piste audio WAV : silence nominal + buzzer piézo 2400 Hz (4s..10s) + chime e-mail."""
    num_samples = SAMPLE_RATE * DURATION_SEC
    samples = np.zeros(num_samples, dtype=np.float32)

    # Buzzer piézoélectrique actif entre t=4.0s et t=10.0s (impulsions 0.28s ON / 0.14s OFF)
    t = np.arange(num_samples) / SAMPLE_RATE
    buzzer_mask = (t >= 4.0) & (t < 10.0)
    cycle_pos = (t - 4.0) % 0.42
    pulse_on = buzzer_mask & (cycle_pos < 0.28)

    # Son piézo riche (fondamentale 2400 Hz + harmonique 4800 Hz atténuée)
    tone = 0.28 * np.sin(2.0 * math.pi * 2400.0 * t) + 0.08 * np.sin(2.0 * math.pi * 4800.0 * t)
    samples[pulse_on] += tone[pulse_on]

    # Chime discret à t=5.1s lors de l'envoi de l'e-mail SMTP
    chime1 = (t >= 5.10) & (t < 5.24)
    chime2 = (t >= 5.25) & (t < 5.45)
    samples[chime1] += 0.20 * np.sin(2.0 * math.pi * 880.0 * t[chime1]) * np.exp(-8.0 * (t[chime1] - 5.10))
    samples[chime2] += 0.22 * np.sin(2.0 * math.pi * 1174.66 * t[chime2]) * np.exp(-6.0 * (t[chime2] - 5.25))

    samples = np.clip(samples, -0.95, 0.95)
    pcm = (samples * 32767.0).astype(np.int16)

    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def cpu_at_time(sec: float) -> tuple[int, int, bool]:
    """Retourne (cpu_pct, jitter_us, attack_active) à l'instant sec."""
    if sec < 4.0:
        return (1 if int(sec) % 2 == 0 else 2), 1, False
    elif sec < 10.0:
        if sec < 4.6:
            return 100, 12, True
        elif sec < 8.5:
            return 98 if int(sec * 2) % 2 == 0 else 100, 12, True
        else:
            return 87, 11, True
    else:
        return 1, 1, False


def build_terminal_lines(sec: float):
    """Construit l'historique progressif des lignes du terminal jusqu'à l'instant sec."""
    lines = [
        ("==============================================================", "#61afef"),
        ("  PASSERELLE SUPERVISION SÉCURITÉ STM32 / FreeRTOS (COM3)     ", "#61afef"),
        ("  Port : COM3 | 115200 bauds | Seuil : 80% | Cooldown : 30s   ", "#abb2bf"),
        ("==============================================================", "#61afef"),
        ("[CONNECTÉ] Écoute de la télémétrie STM32 NUCLEO-F401RE...", "#98c379"),
        ("", "#abb2bf"),
    ]

    events = [
        (0.5, "[12:40:01] [.........................]   1% | cpu=1% jitter=1us miss=0", "#98c379"),
        (1.5, "[12:40:02] [.........................]   2% | cpu=2% jitter=2us miss=0", "#98c379"),
        (2.5, "[12:40:03] [.........................]   1% | cpu=1% jitter=1us miss=0", "#98c379"),
        (3.5, "[12:40:04] [.........................]   1% | cpu=1% jitter=1us miss=0", "#98c379"),
        (4.0, "[12:40:04] [#########################] 100% | cpu=100% jitter=12us miss=0", "#e06c75"),
        (4.1, "!! [12:40:04] TRAME REÇUE : ALERT,100", "#e5c07b"),
        (4.3, ">> [ALERTE SÉCURITÉ] CPU = 100% ! Buzzer GPIO PB0 ACTIVÉ", "#e06c75"),
        (5.1, ">> [EMAIL ENVOYÉ] Alerte transmise à admin_securite@domaine.com", "#61afef"),
        (5.3, ">> [AUDIT CSV] Incident consigné dans alerts_history.csv", "#c678dd"),
        (6.0, "[12:40:06] [########################.]  98% | cpu=98% jitter=12us miss=0", "#e06c75"),
        (7.5, "[12:40:07] [#########################] 100% | cpu=100% jitter=12us miss=0", "#e06c75"),
        (8.8, "[12:40:08] [#####################....]  87% | cpu=87% jitter=11us miss=0", "#e06c75"),
        (10.0, "[12:40:10] [.........................]   1% | cpu=1% jitter=1us miss=0", "#98c379"),
        (11.2, "OK [12:40:11] Fin attaque : Buzzer OFF | Tâche critique préservée", "#98c379"),
        (12.4, "[12:40:12] [.........................]   1% | cpu=1% jitter=1us miss=0", "#98c379"),
    ]

    for t_ev, text, color in events:
        if sec >= t_ev:
            lines.append((text, color))

    return lines[-18:]


def render_frame(frame_idx: int) -> Image.Image:
    sec = frame_idx / FPS
    cpu, jitter, attack = cpu_at_time(sec)
    buzzer_pulse = attack and (((sec - 4.0) % 0.42) < 0.28)
    email_sent = sec >= 5.1

    img = Image.new("RGB", (WIDTH, HEIGHT), "#0d1117")
    draw = ImageDraw.Draw(img)

    # En-tête supérieur
    header_bg = "#2b1218" if attack else "#161b22"
    draw.rectangle([0, 0, WIDTH, 64], fill=header_bg)
    draw.line([0, 64, WIDTH, 64], fill="#e06c75" if attack else "#30363d", width=2)

    draw.text((24, 18), "SOC EMBARQUÉ STM32 / FreeRTOS — SIMULATION EN DIRECT", font=FONT_TITLE, fill="#f0f6fc")

    # Badge d'état global
    if attack:
        badge_col = "#da3633" if (frame_idx // 8) % 2 == 0 else "#b62324"
        badge_txt = f"ALERTE ATTAQUE DoS (CPU {cpu}%)"
    else:
        badge_col = "#238636"
        badge_txt = "SYSTÈME NOMINAL (PROTÉGÉ)"
    draw.rounded_rectangle([910, 14, 1256, 50], radius=8, fill=badge_col)
    draw.text((930, 22), badge_txt, font=FONT_UI_BOLD, fill="#ffffff")

    # Panneau gauche : Terminal (x: 20..760, y: 84..695)
    draw.rounded_rectangle([20, 84, 760, 695], radius=10, fill="#0b0f14", outline="#30363d", width=2)
    draw.rectangle([20, 84, 760, 116], fill="#161b22")
    draw.ellipse([36, 94, 48, 106], fill="#ff5f56")
    draw.ellipse([56, 94, 68, 106], fill="#ffbd2e")
    draw.ellipse([76, 94, 88, 106], fill="#27c93f")
    draw.text((106, 92), "PowerShell — python pc_client/serial_alert_bridge.py --port COM3", font=FONT_SMALL, fill="#8b949e")

    term_lines = build_terminal_lines(sec)
    y_cursor = 130
    for text, color in term_lines:
        draw.text((34, y_cursor), text, font=FONT_MONO, fill=color)
        y_cursor += 28

    # Panneau haut-droit : État Matériel (Buzzer + RTOS) (x: 780..1260, y: 84..270)
    draw.rounded_rectangle([780, 84, 1260, 270], radius=10, fill="#161b22", outline="#30363d", width=2)
    draw.text((800, 98), "ÉTAT MATÉRIEL & TEMPS RÉEL (STM32F401RE)", font=FONT_UI_BOLD, fill="#58a6ff")

    # Indicateur Buzzer PB0
    buz_fill = "#da3633" if buzzer_pulse else ("#6e2020" if attack else "#21262d")
    buz_outline = "#ff7b72" if buzzer_pulse else "#30363d"
    draw.rounded_rectangle([800, 134, 1020, 245], radius=8, fill=buz_fill, outline=buz_outline, width=2)
    draw.text((816, 146), "BUZZER GPIO PB0", font=FONT_UI_BOLD, fill="#ffffff")
    if buzzer_pulse:
        draw.text((816, 178), "ACTIF (2400 Hz)", font=FONT_UI_BOLD, fill="#ffebe9")
        draw.text((816, 208), "Alarme sonore ON", font=FONT_SMALL, fill="#ffdcd7")
    elif attack:
        draw.text((816, 178), "PULSÉ (2400 Hz)", font=FONT_UI_BOLD, fill="#ffdcd7")
        draw.text((816, 208), "Alarme sonore ON", font=FONT_SMALL, fill="#ffdcd7")
    else:
        draw.text((816, 178), "INACTIF (OFF)", font=FONT_UI_BOLD, fill="#8b949e")
        draw.text((816, 208), "Silence nominal", font=FONT_SMALL, fill="#6e7681")

    # Indicateur RTOS Jitter & Deadline Miss
    draw.rounded_rectangle([1036, 134, 1240, 245], radius=8, fill="#0d1117", outline="#30363d", width=1)
    draw.text((1050, 146), "DÉTERMINISME RTOS", font=FONT_UI_BOLD, fill="#7ee787")
    draw.text((1050, 178), f"CPU Charge  : {cpu}%", font=FONT_MONO_BOLD, fill="#ff7b72" if attack else "#7ee787")
    draw.text((1050, 202), f"Jitter Max  : {jitter} us", font=FONT_MONO, fill="#c9d1d9")
    draw.text((1050, 224), "Deadline Miss: 0", font=FONT_MONO_BOLD, fill="#7ee787")

    # Panneau milieu-droit : Courbe CPU temps réel (x: 780..1260, y: 286..456)
    draw.rounded_rectangle([780, 286, 1260, 456], radius=10, fill="#161b22", outline="#30363d", width=2)
    draw.text((800, 298), "COURBE DE CHARGE CPU (%)", font=FONT_UI_BOLD, fill="#58a6ff")
    gx0, gy0, gx1, gy1 = 800, 328, 1240, 440
    draw.rectangle([gx0, gy0, gx1, gy1], fill="#0b0f14", outline="#30363d")

    # Ligne seuil 80%
    y_thresh = int(gy1 - 0.80 * (gy1 - gy0))
    draw.line([gx0, y_thresh, gx1, y_thresh], fill="#d29922", width=1)
    draw.text((gx0 + 6, y_thresh - 16), "Seuil 80%", font=FONT_SMALL, fill="#d29922")

    # Tracé historique sur les 10 dernières secondes
    pts = []
    num_pts = 80
    for i in range(num_pts):
        t_sample = max(0.0, sec - 10.0 + (i / (num_pts - 1)) * 10.0)
        c_val, _, _ = cpu_at_time(t_sample)
        px = int(gx0 + (i / (num_pts - 1)) * (gx1 - gx0))
        py = int(gy1 - (c_val / 100.0) * (gy1 - gy0))
        pts.append((px, py))
    if len(pts) > 1:
        draw.line(pts, fill="#ff7b72" if attack else "#3fb950", width=3)

    # Panneau bas-droit : Notification E-mail SMTP (x: 780..1260, y: 472..695)
    mail_outline = "#58a6ff" if email_sent else "#30363d"
    draw.rounded_rectangle([780, 472, 1260, 695], radius=10, fill="#161b22", outline=mail_outline, width=2)
    draw.text((800, 486), "ALERTE E-MAIL SMTP (TLS)", font=FONT_UI_BOLD, fill="#58a6ff")

    if email_sent:
        draw.rounded_rectangle([800, 518, 1240, 678], radius=8, fill="#0d1117", outline="#388bfd", width=1)
        draw.text((816, 528), "Statut : ENVOYÉ AVEC SUCCÈS (SMTP 587 TLS)", font=FONT_UI_BOLD, fill="#7ee787")
        draw.text((816, 554), "De     : stm32.soc.monitor@gmail.com", font=FONT_SMALL, fill="#c9d1d9")
        draw.text((816, 574), "À      : admin_securite@domaine.com", font=FONT_SMALL, fill="#c9d1d9")
        draw.text((816, 594), "Objet  : [ALERTE STM32] Surcharge CPU 100%", font=FONT_SMALL, fill="#ff7b72")
        draw.line([816, 616, 1224, 616], fill="#30363d", width=1)
        draw.text((816, 624), "Trame : ALERT,100 | Buzzer PB0 activé", font=FONT_SMALL, fill="#8b949e")
        draw.text((816, 646), "RTOS  : Tâche critique OK (jitter=12us, miss=0)", font=FONT_SMALL, fill="#7ee787")
    else:
        draw.text((800, 560), "En attente d'incident critique (seuil >= 80%)...", font=FONT_UI, fill="#8b949e")
        draw.text((800, 590), "Aucun e-mail déclenché en régime nominal.", font=FONT_SMALL, fill="#6e7681")

    return img


def main():
    import imageio_ffmpeg

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    print(f"[INFO] Utilisation de ffmpeg : {ffmpeg_exe}")

    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = os.path.join(tmpdir, "audio.wav")
        raw_mp4 = os.path.join(tmpdir, "video_only.mp4")

        print("[1/3] Synthèse audio du buzzer piézoélectrique + notification mail...")
        generate_audio_wav(wav_path)

        print(f"[2/3] Rendu des {TOTAL_FRAMES} images HD ({WIDTH}x{HEIGHT} @ {FPS} fps)...")
        cmd_video = [
            ffmpeg_exe,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{WIDTH}x{HEIGHT}",
            "-pix_fmt", "rgb24",
            "-r", str(FPS),
            "-i", "-",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            raw_mp4,
        ]
        proc = subprocess.Popen(cmd_video, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for idx in range(TOTAL_FRAMES):
            frame = render_frame(idx)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        stderr_v = proc.stderr.read().decode("utf-8", errors="replace")
        if proc.wait() != 0:
            raise RuntimeError(f"Erreur encodage vidéo : {stderr_v}")

        print("[3/3] Fusion vidéo + piste audio dans docs/simulation_demo.mp4...")
        cmd_mux = [
            ffmpeg_exe,
            "-y",
            "-i", raw_mp4,
            "-i", wav_path,
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            OUTPUT_MP4,
        ]
        res = subprocess.run(cmd_mux, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Erreur muxage audio/vidéo : {res.stderr}")

    size_kb = os.path.getsize(OUTPUT_MP4) / 1024.0
    print(f"[SUCCÈS] Vidéo générée : {OUTPUT_MP4} ({size_kb:.1f} Ko)")


if __name__ == "__main__":
    main()
