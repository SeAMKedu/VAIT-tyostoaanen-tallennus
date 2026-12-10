# FI: Kamera etsii värimerkkiä käyttäjän valitsemalta kuva-alueelta.
# EN: The camera looks for a colour mark in a region selected by the user.
# FI: OpenCV käsittelee kuvan. Ääni tallennetaan paikallisiin WAV-tiedostoihin.
# EN: OpenCV processes the image. Audio is saved to local WAV files.

import cv2
import csv
import datetime as dt
import json
import logging
import os
import platform
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import Canvas, Checkbutton, Entry, Frame, Label, OptionMenu, StringVar, BooleanVar, Button

import numpy as np
from PIL import Image, ImageTk

# FI: Picamera2 tarvitaan Raspberry Pi:n CSI-kameralle. Muilla alustoilla käytetään OpenCV:tä.
# EN: Picamera2 is needed for the Raspberry Pi CSI camera. Other platforms use OpenCV.
try:
    from picamera2 import Picamera2
except Exception:
    Picamera2 = None

# FI: Säilytä äänen tuontivirhe, jotta käyttöliittymä voi näyttää, miksi äänitys ei ole käytettävissä.
# EN: Keep the audio import error so the interface can explain why recording is unavailable.
try:
    import sounddevice as sd
    import soundfile as sf
    AUDIO_IMPORT_ERROR = None
except Exception as e:
    sd = None
    sf = None
    AUDIO_IMPORT_ERROR = e


# ============================================================
# FI: Asetukset. Muokkaa näitä ensin.
# EN: Settings. Edit these first.
# ============================================================

APP_TITLE = "Colour-Triggered Audio Recorder"
LOG_FILE = "colour_audio_recorder.log"

# FI: Kamera. auto kokeilee Pi:n CSI-kameraa ensin ja tarvittaessa OpenCV:tä.
# EN: Camera. auto tries the Pi CSI camera first and falls back to OpenCV when needed.
# FI: Valitse "picamera2" vain Pi:n CSI-kameralle tai "opencv" esimerkiksi USB-kameralle.
# EN: Choose "picamera2" for Pi CSI only or "opencv" for a camera such as a USB webcam.
CAMERA_BACKEND = "auto"

# FI: Valitse kameran numero. Linuxissa USB-kameran voi osoittaa myös laitepolulla, kuten /dev/video0.
# EN: Select the camera index. On Linux, a USB camera can also be selected by a path such as /dev/video0.
CAM_ID = 0

# FI: Pyydetty kuvan koko ja kuvataajuus. Kamera-ajuri päättää, mitä arvoja se tukee.
# EN: Requested frame size and frame rate. The camera driver decides which values it supports.
CAM_WIDTH = 1280
CAM_HEIGHT = 720
CAM_FPS = 25

# FI: Esikatselun koko. Tunnistusalueen (ROI) koordinaatit tallennetaan tämän kuvan pikseleinä.
# EN: Preview size. The region of interest (ROI) is stored in this image's pixel coordinates.
UI_WIDTH = 640
UI_HEIGHT = 360

# FI: Viive ennen seuraavaa päivityskierrosta. Myös kuvan käsittely vie aikaa.
# EN: Delay before the next update. Image processing time is additional.
LOOP_DELAY_MS = 35

# FI: Ääni. WAV-näytteenottotaajuuden on sovittava valitulle äänitulolle.
# EN: Audio. The selected input device must support the WAV sample rate.
AUDIO_SAMPLE_RATE = 48000

# FI: Kanavien määrä. 1 tarkoittaa monoa ja 2 stereota, jos äänitulo tukee sitä.
# EN: Channel count. 1 means mono and 2 means stereo if supported by the input device.
AUDIO_CHANNELS = 1

# FI: Kokeile ensin 24-bittistä WAV-tiedostoa ja käynnistysvirheen jälkeen 16-bittistä.
# EN: Try 24-bit WAV first and retry with 16-bit WAV if startup fails.
AUDIO_SUBTYPES_TO_TRY = ["PCM_24", "PCM_16"]

# FI: None käyttää oletusäänituloa. Tulo voidaan valita myös numerolla tai nimellä.
# EN: None uses the default audio input. A device index or name can also select an input.
AUDIO_DEVICE = None

# FI: PortAudion lohkokoko näytekehyksinä. Äänen takaisinkutsufunktio käsittelee yhden lohkon kerrallaan.
# EN: PortAudio block size in sample frames. The audio callback handles one block at a time.
AUDIO_BLOCKSIZE = 1024

# FI: Värintunnistus. Magenta ja neonvihreä ovat esimerkkejä fyysisen merkin väreistä.
# EN: Colour detection. Magenta and neon green are example colours for the physical mark.
DEFAULT_COLOUR = "magenta"

# FI: Värin on näyttävä näin monella peräkkäisellä tunnistuskierroksella ennen äänitystä.
# EN: The colour must be detected on this many consecutive updates before recording starts.
START_CONFIRM_FRAMES = 3

# FI: Äänitys päättyy, kun väri on ollut poissa näin monta sekuntia ja vähimmäiskesto on täyttynyt.
# EN: Recording ends once the colour has been absent this long and the minimum duration has elapsed.
STOP_AFTER_MISSING_SECONDS = 1

# FI: Lyhin sallittu äänitysaika sekunteina, kun pysäytys perustuu värin katoamiseen.
# EN: Minimum recording duration in seconds when stopping because the colour disappears.
MIN_RECORD_SECONDS = 0.5

# FI: Pysäytyksen jälkeen värin on pysyttävä poissa näin monta tunnistuskierrosta ennen uutta laukaisua.
# EN: After stopping, the colour must stay absent for this many updates before the next trigger.
POST_STOP_CLEAR_FRAMES = 10

# FI: Vähimmäisosuus tunnistusalueen pikseleistä, joiden pitää vastata valittua väriä.
# EN: Minimum percentage of ROI pixels that must match the selected colour.
MIN_MATCH_PERCENT = 1.0

# FI: Suurimman yhtenäisen värialueen vähimmäiskoko pikseleinä. Suodattaa hajapisteitä ja pieniä heijastuksia.
# EN: Minimum size of the largest connected colour region in pixels. Filters speckles and small reflections.
MIN_BLOB_AREA_PIXELS = 80

# FI: Maskin siistimiseen käytettävän neliön sivun pituus. Arvo 1 ohittaa siistimisen.
# EN: Side length of the square used to clean up the mask. A value of 1 skips cleanup.
MORPH_KERNEL_SIZE = 5

# FI: Hiirellä rajatun alueen vähimmäisleveys ja -korkeus esikatselun pikseleinä.
# EN: Minimum width and height of a mouse-drawn region in preview pixels.
MIN_ROI_SIZE = 20

# FI: HSV-esiasetukset. OpenCV:n sävyasteikko on 0–179. Punainen jatkuu asteikon nollakohdan yli.
# EN: HSV presets. OpenCV hue ranges from 0 to 179. Red wraps around through zero.
COLOUR_PRESETS = {
    "magenta": {"lower": (140, 80, 80), "upper": (175, 255, 255)},
    "green":   {"lower": (40, 80, 80),  "upper": (85, 255, 255)},
    "orange":  {"lower": (5, 100, 100), "upper": (25, 255, 255)},
    "yellow":  {"lower": (20, 80, 100), "upper": (38, 255, 255)},
    "blue":    {"lower": (95, 80, 80),  "upper": (130, 255, 255)},
    "red":     {"lower": (170, 80, 80), "upper": (10, 255, 255)},
}

# FI: Tiedostot. Tallenteet tulevat päiväkansioihin. Raspberry Pi:llä voi käyttää arvoa SAVE_ROOT = "audio".
# EN: Files. Recordings go into dated folders. On Raspberry Pi, SAVE_ROOT = "audio" is an option.
# FI: Alla on Windowsin tallennuspolku. WAV-tiedoston nimessä ovat aikaleima ja valittu väri.
# EN: The setting below is the Windows output path. Each WAV filename contains a timestamp and colour.
SAVE_ROOT = r"C:\temp\audio"
# FI: Asetustiedosto ja sovellusloki luodaan ohjelman nykyiseen työhakemistoon.
# EN: The configuration file and application log are created in the current working directory.
CONFIG_FILE = "colour_audio_config.json"
# FI: CSV-lokissa käytetään puolipistettä ja UTF-8-merkistöä, jossa on BOM-tunniste.
# EN: The CSV log uses semicolons and UTF-8 encoding with a byte order mark (BOM).
CSV_DELIMITER = ";"
CSV_ENCODING = "utf-8-sig"

# FI: Käyttöliittymä. Tallennettu asetus voi ohittaa nämä käynnistysoletukset.
# EN: Interface. Saved settings can override these startup defaults.
START_MONITORING_ON_LAUNCH = True
SHOW_MASK_OVERLAY_ON_LAUNCH = True


# ============================================================
# FI: Sovelluksen toteutus.
# EN: Application code.
# ============================================================

# FI: Alusta lokitus ja varmista, että tallennuskansio on olemassa jo moduulia ladattaessa.
# EN: Configure logging and create the output directory when the module is loaded.
logging.basicConfig(filename=LOG_FILE, level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")
os.makedirs(SAVE_ROOT, exist_ok=True)


# FI: Tunnista Raspberry Pi Linuxin laitetiedoista. Muu ympäristö käsitellään yleisenä alustana.
# EN: Identify a Raspberry Pi from Linux device metadata. Other environments use the generic path.
def is_pi():
    try:
        with open("/proc/device-tree/model", "r", encoding="utf-8", errors="ignore") as f:
            return "Raspberry Pi" in f.read()
    except Exception:
        return False


# FI: Muunna värin nimi tiedostonimeen sopivaksi. Korvaa esimerkiksi välilyönnit alaviivoilla.
# EN: Make the colour name suitable for a filename. For example, replace spaces with underscores.
def safe_name(text):
    s = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(text).lower())
    return s.strip("_") or "colour"


# FI: OpenCV-kameran sovitin tarjoaa samat avaus-, luku- ja sulkutoiminnot kuin Pi-kamera.
# EN: The OpenCV camera adapter exposes the same status, read and release methods as the Pi camera.
class CvCamera:
    def __init__(self, source):
        system = platform.system().lower()
        # FI: Valitse Windowsissa DirectShow ja Linuxissa V4L2. Muualla OpenCV valitsee kaappausrajapinnan.
        # EN: Use DirectShow on Windows and V4L2 on Linux. Elsewhere OpenCV selects the capture backend.
        backend = cv2.CAP_DSHOW if system == "windows" else cv2.CAP_V4L2 if system == "linux" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(source, backend)
        # FI: Pyydä Linux-kameralta MJPG-kuvamuoto ja aseta kameralle haluttu koko ja kuvataajuus.
        # EN: Request MJPG on Linux and set the desired frame size and rate on the capture device.
        if system == "linux":
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_HEIGHT)
        self.cap.set(cv2.CAP_PROP_FPS, CAM_FPS)

    def read(self):
        return self.cap.read() if self.cap and self.cap.isOpened() else (False, None)

    def isOpened(self):
        return bool(self.cap and self.cap.isOpened())

    def release(self):
        if self.cap:
            self.cap.release()


# FI: PiCamera sovittaa Raspberry Pi:n CSI-kameran sovelluksen kamerarajapintaan.
# EN: PiCamera adapts the Raspberry Pi CSI camera to the app's camera interface.
class PiCamera:
    def __init__(self, camera_num):
        if Picamera2 is None:
            raise RuntimeError("Picamera2 missing: sudo apt install -y python3-picamera2")
        self.cam = Picamera2(camera_num=int(camera_num))
        # FI: Pyydä Picamera2:lta kuva RGB888-muodossa ja anna kameralle aikaa käynnistyä.
        # EN: Request RGB888 frames from Picamera2 and allow time for the camera to start.
        cfg = self.cam.create_video_configuration(
            main={"size": (CAM_WIDTH, CAM_HEIGHT), "format": "RGB888"},
            controls={"FrameRate": float(CAM_FPS)},
            buffer_count=4,
        )
        self.cam.configure(cfg)
        self.cam.start()
        time.sleep(1.0)
        self.opened = True

    def read(self):
        if not self.opened:
            return False, None
        # FI: Muunna kuva samaan BGR-kanavajärjestykseen, jota OpenCV:n kautta luetut kuvat käyttävät.
        # EN: Convert the frame to the same BGR channel order used by frames read through OpenCV.
        rgb = self.cam.capture_array()
        return (True, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)) if rgb is not None and rgb.size else (False, None)

    def isOpened(self):
        return self.opened

    def release(self):
        try:
            self.opened = False
            self.cam.stop()
            self.cam.close()
        except Exception:
            pass


# FI: Palauta kameran lisäksi sen rajapinta, lähde ja mahdolliset virheilmoitukset käyttöliittymälle.
# EN: Return the camera along with its backend, source and any error messages for the interface.
def open_camera():
    errors = []
    # FI: Kokeile Pi:n CSI-kameraa vain Raspberry Pi:llä, kun kameratunnus on numero.
    # EN: Try the Pi CSI camera only on a Raspberry Pi when the camera source is an integer.
    if CAMERA_BACKEND in ("auto", "picamera2") and is_pi() and isinstance(CAM_ID, int):
        try:
            cam = PiCamera(CAM_ID)
            ok, frame = cam.read()
            if ok and frame is not None:
                return cam, "picamera2", str(CAM_ID), ""
            cam.release()
            errors.append("Picamera2 opened but returned no frames")
        except Exception as e:
            errors.append(f"Picamera2: {e}")
            if CAMERA_BACKEND == "picamera2":
                return None, "picamera2", str(CAM_ID), " | ".join(errors)

    if CAMERA_BACKEND in ("auto", "opencv"):
        # FI: Linuxissa kokeillaan ensin laitepolkua ja sitten kameran numeroa.
        # EN: On Linux, try the device path first and then the camera index.
        sources = [CAM_ID]
        if platform.system().lower() == "linux" and isinstance(CAM_ID, int):
            sources = [f"/dev/video{CAM_ID}", CAM_ID]
        for source in sources:
            try:
                cam = CvCamera(source)
                # FI: Varmista kuvan saanti ennen kameran hyväksymistä. Osa kameroista tarvitsee muutaman yrityksen.
                # EN: Require a usable frame before accepting the camera. Some devices need several attempts.
                for _ in range(10):
                    ok, frame = cam.read()
                    if ok and frame is not None:
                        return cam, "opencv", str(source), ""
                    time.sleep(0.05)
                errors.append(f"OpenCV {source}: no frames")
                cam.release()
            except Exception as e:
                errors.append(f"OpenCV {source}: {e}")
    return None, "none", str(CAM_ID), " | ".join(errors)


# FI: Äänitys käyttää PortAudio-tulovirtaa ja erillistä tiedostoon kirjoittavaa säiettä.
# EN: Recording uses a PortAudio input stream and a separate thread for writing the file.
class AudioRecorder:
    def __init__(self):
        self.stream = None
        self.file = None
        self.q = None
        self.thread = None
        self.stop_event = threading.Event()
        self.path = ""
        self.started_at = None
        self.stopped_at = None
        self.frames = 0
        self.dropped = 0
        self.error = ""
        self.subtype = ""
        self.fallback_used = False

    def available(self):
        return sd is not None and sf is not None

    def recording(self):
        return self.stream is not None

    # FI: Hae käyttöliittymään äänitulon nimi, kanavamäärän yläraja ja oletusnäytteenottotaajuus.
    # EN: Query the input name, maximum channel count and default sample rate for display.
    def input_status(self):
        if not self.available():
            return f"Audio libraries missing: {AUDIO_IMPORT_ERROR}"
        try:
            info = sd.query_devices(AUDIO_DEVICE, "input")
            return f"{info.get('name')} | max channels {info.get('max_input_channels')} | default {info.get('default_samplerate')} Hz"
        except Exception as e:
            return f"Cannot query input: {e}"

    def start(self, path):
        if not self.available():
            raise RuntimeError(f"Audio libraries missing: {AUDIO_IMPORT_ERROR}")
        # FI: Kokeile WAV-muodot asetusten järjestyksessä ja vapauta epäonnistuneen yrityksen resurssit.
        # EN: Try WAV subtypes in configured order and release resources from each failed attempt.
        errors = []
        for i, subtype in enumerate(AUDIO_SUBTYPES_TO_TRY):
            try:
                self._start(path, subtype, fallback_used=i > 0)
                return
            except Exception as e:
                errors.append(f"{subtype}: {e}")
                self._cleanup()
        raise RuntimeError("Could not start audio: " + " | ".join(errors))

    def _start(self, path, subtype, fallback_used=False):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.started_at = dt.datetime.now()
        self.stopped_at = None
        self.frames = 0
        self.dropped = 0
        self.error = ""
        self.subtype = subtype
        self.fallback_used = fallback_used
        # FI: Rajattu jono rajoittaa muistinkäyttöä, jos tiedostoon kirjoittaminen hidastuu.
        # EN: The bounded queue limits memory use if file writes fall behind.
        self.q = queue.Queue(maxsize=200)
        self.stop_event.clear()
        self.file = sf.SoundFile(path, "w", samplerate=AUDIO_SAMPLE_RATE, channels=AUDIO_CHANNELS, subtype=subtype, format="WAV")

        # FI: Kopioi äänilohko jonoon odottamatta. Täyden jonon vuoksi ohitetut lohkot lasketaan.
        # EN: Copy each audio block into the queue without waiting. Count blocks dropped when the queue is full.
        def callback(indata, frames, time_info, status):
            if status:
                logging.warning("Audio callback: %s", status)
            try:
                self.q.put_nowait(indata.copy())
            except queue.Full:
                self.dropped += 1

        # FI: Tulovirta tuottaa liukulukuja. SoundFile kirjoittaa ne valitulla PCM-bittisyvyydellä.
        # EN: The input stream supplies floating-point samples. SoundFile writes them at the selected PCM bit depth.
        self.stream = sd.InputStream(
            samplerate=AUDIO_SAMPLE_RATE,
            blocksize=AUDIO_BLOCKSIZE,
            channels=AUDIO_CHANNELS,
            dtype="float32",
            device=AUDIO_DEVICE,
            callback=callback,
        )
        self.thread = threading.Thread(target=self._writer, daemon=True)
        self.thread.start()
        self.stream.start()
        logging.info("Recording started: %s subtype=%s", path, subtype)

    def _writer(self):
        try:
            # FI: Jatka jonon purkamista pysäytyspyynnön jälkeen, kunnes kaikki jonossa olevat lohkot on käsitelty.
            # EN: After a stop request, keep processing blocks until the queue is empty.
            while not self.stop_event.is_set() or not self.q.empty():
                try:
                    block = self.q.get(timeout=0.2)
                except queue.Empty:
                    continue
                self.file.write(block)
                # FI: Kesto lasketaan tiedostoon kirjoitettujen näytekehysten perusteella.
                # EN: Duration is calculated from sample frames written to disk.
                self.frames += len(block)
        except Exception as e:
            self.error = str(e)
            logging.exception("Audio writer error")
        finally:
            try:
                self.file.flush()
                self.file.close()
            except Exception:
                pass

    def stop(self):
        if not self.recording():
            return self.result()
        # FI: Pysäytä tulovirta ennen kirjoittajan pysäytyspyyntöä, jotta uusia lohkoja ei enää saavu.
        # EN: Stop the input stream before signalling the writer so no new blocks arrive.
        try:
            self.stream.stop()
            self.stream.close()
        except Exception as e:
            self.error = str(e)
        self.stream = None
        self.stopped_at = dt.datetime.now()
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
        logging.info("Recording stopped: %s", self.path)
        return self.result()

    # FI: Vapauta mahdollisesti avatut resurssit, jos äänityksen käynnistys epäonnistui kesken.
    # EN: Release any open resources after a recording startup failure.
    def _cleanup(self):
        try:
            if self.stream:
                self.stream.close()
        except Exception:
            pass
        self.stream = None
        self.stop_event.set()
        try:
            if self.file:
                self.file.close()
        except Exception:
            pass

    # FI: Kokoa äänityksen tulos, jota käyttävät tilanäyttö ja CSV-loki.
    # EN: Collect recording results for the status display and CSV log.
    def result(self):
        return {
            "path": self.path,
            "started_at": self.started_at,
            "stopped_at": self.stopped_at,
            "duration": self.frames / float(AUDIO_SAMPLE_RATE) if AUDIO_SAMPLE_RATE else 0,
            "frames": self.frames,
            "dropped": self.dropped,
            "error": self.error,
            "subtype": self.subtype,
            "fallback_used": self.fallback_used,
        }


# FI: Sovellus yhdistää kameran esikatselun, värintunnistuksen, äänityksen ja asetukset.
# EN: The app brings together camera preview, colour detection, audio recording and settings.
class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1120x720")
        self.root.configure(bg="#0f172a")

        self.cam = None
        self.cam_backend = "none"
        self.cam_source = str(CAM_ID)
        self.cam_error = ""
        self.audio = AudioRecorder()

        # FI: Raakakuva ja esikatselukuva säilytetään erikseen. Tunnistusalue on esikatselun koordinaatistossa.
        # EN: The raw and preview frames are kept separately. The ROI uses preview coordinates.
        self.raw = None
        self.frame = None
        self.canvas_img = None
        self.roi = None
        self.drawing = False
        self.draw_start = (0, 0)
        self.draw_roi = None

        # FI: Tilan muuttujat seuraavat värin näkymistä, katoamista ja uuden laukaisun odotusta.
        # EN: State variables track colour visibility, disappearance and the wait before rearming.
        self.state = "SET ROI"
        self.visible_frames = 0
        self.missing_since = None
        self.wait_clear = False
        self.clear_frames = 0
        self.rec_started_monotonic = None

        # FI: Kokoa osuma- ja pinta-alatiedot, jotta tallenteen tunnistus voidaan jäljittää lokista.
        # EN: Collect match and area statistics so each recording's detection can be traced in the log.
        self.match_pct = 0.0
        self.blob_area = 0
        self.visible = False
        self.peak_match = 0.0
        self.peak_blob = 0
        self.sum_match = 0.0
        self.samples = 0
        self.start_match = 0.0
        self.start_blob = 0
        self.last_file = ""
        self.interrupted_shutdown = False

        # FI: Tkinterin kentissä arvot ovat tekstiä. Tunnistus käyttää tarkistettuja lukuarvoja.
        # EN: Tkinter fields hold text. Detection uses the validated numeric values.
        p = COLOUR_PRESETS[DEFAULT_COLOUR]
        self.colour = StringVar(value=DEFAULT_COLOUR)
        self.monitor = BooleanVar(value=START_MONITORING_ON_LAUNCH)
        self.show_mask = BooleanVar(value=SHOW_MASK_OVERLAY_ON_LAUNCH)
        self.h1, self.s1, self.v1 = [StringVar(value=str(x)) for x in p["lower"]]
        self.h2, self.s2, self.v2 = [StringVar(value=str(x)) for x in p["upper"]]
        self.min_match = StringVar(value=str(MIN_MATCH_PERCENT))
        self.min_blob = StringVar(value=str(MIN_BLOB_AREA_PIXELS))
        self.stop_missing = StringVar(value=str(STOP_AFTER_MISSING_SECONDS))

        self.hsv_lower = p["lower"]
        self.hsv_upper = p["upper"]
        self.min_match_value = MIN_MATCH_PERCENT
        self.min_blob_value = MIN_BLOB_AREA_PIXELS
        self.stop_missing_value = STOP_AFTER_MISSING_SECONDS

        # FI: Rakenna käyttöliittymä ja lataa asetukset ennen kameran ja päivityssilmukan käynnistystä.
        # EN: Build the interface and load settings before starting the camera and update loop.
        self.build_ui()
        self.load_config()
        self.apply_settings(silent=True)
        self.reconnect_camera()
        self.update_loop()

    def build_ui(self):
        # FI: Vasemmalla näytetään esikatselu ja rajaus. Hiiren tapahtumat ohjaavat alueen piirtämistä.
        # EN: The preview and region are shown on the left. Mouse events control region selection.
        left = Frame(self.root, bg="#0f172a")
        left.pack(side=tk.LEFT, padx=15, pady=15, anchor="n")
        Label(left, text="Draw ROI around drill bit colour mark position", fg="#fbbf24", bg="#0f172a", font=("Arial", 12, "bold")).pack(anchor="w")
        self.canvas = Canvas(left, width=UI_WIDTH, height=UI_HEIGHT, bg="black", highlightthickness=0)
        self.canvas.pack(pady=5)
        self.canvas.bind("<Button-1>", self.mouse_down)
        self.canvas.bind("<B1-Motion>", self.mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.mouse_up)
        Label(left, text="Red overlay = detected target-colour pixels", fg="#cbd5e1", bg="#0f172a", font=("Consolas", 10)).pack(anchor="w")

        # FI: Oikealle sijoitetaan tila, kameran ja mikrofonin tiedot sekä tunnistuksen asetukset.
        # EN: The right side contains status, camera and microphone information, and detection settings.
        right = Frame(self.root, bg="#0f172a")
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=15, pady=15)
        self.status = Label(right, text="SET ROI", fg="#94a3b8", bg="#0f172a", font=("Helvetica", 28, "bold"))
        self.status.pack()
        self.reason = Label(right, text="Draw ROI, choose colour, then enable monitoring.", fg="#cbd5e1", bg="#1e293b", font=("Consolas", 10), width=55, wraplength=470, justify="left", padx=10, pady=10)
        self.reason.pack(pady=8)

        controls = Frame(right, bg="#111827")
        controls.pack(fill=tk.X, pady=6)
        Checkbutton(controls, text="Monitoring", variable=self.monitor, fg="#e5e7eb", bg="#111827", selectcolor="#111827").grid(row=0, column=0, padx=8, pady=8, sticky="w")
        Checkbutton(controls, text="Mask overlay", variable=self.show_mask, fg="#e5e7eb", bg="#111827", selectcolor="#111827").grid(row=0, column=1, padx=8, pady=8, sticky="w")
        Button(controls, text="Reconnect camera", command=self.reconnect_camera, bg="#0ea5e9", fg="white").grid(row=0, column=2, padx=8, pady=8)
        Button(controls, text="Save config", command=self.save_config, bg="#475569", fg="white").grid(row=0, column=3, padx=8, pady=8)

        cfg = Frame(right, bg="#111827")
        cfg.pack(fill=tk.X, pady=6)
        Label(cfg, text="Colour", fg="#93c5fd", bg="#111827", font=("Arial", 11, "bold")).grid(row=0, column=0, padx=8, pady=6, sticky="w")
        OptionMenu(cfg, self.colour, *COLOUR_PRESETS.keys(), command=self.choose_colour).grid(row=0, column=1, padx=4, pady=6, sticky="ew")
        Label(cfg, text="Min %", fg="#e5e7eb", bg="#111827").grid(row=0, column=2, padx=4)
        Entry(cfg, textvariable=self.min_match, width=7).grid(row=0, column=3, padx=4)
        Label(cfg, text="Blob px", fg="#e5e7eb", bg="#111827").grid(row=0, column=4, padx=4)
        Entry(cfg, textvariable=self.min_blob, width=7).grid(row=0, column=5, padx=4)
        Label(cfg, text="Stop s", fg="#e5e7eb", bg="#111827").grid(row=0, column=6, padx=4)
        Entry(cfg, textvariable=self.stop_missing, width=7).grid(row=0, column=7, padx=4)
        Button(cfg, text="Apply", command=self.apply_settings, bg="#3b82f6", fg="white").grid(row=0, column=8, padx=8)

        hsv = Frame(right, bg="#111827")
        hsv.pack(fill=tk.X, pady=6)
        for i, (name, var) in enumerate([("H low", self.h1), ("S low", self.s1), ("V low", self.v1), ("H high", self.h2), ("S high", self.s2), ("V high", self.v2)]):
            Label(hsv, text=name, fg="#e5e7eb", bg="#111827").grid(row=0, column=i * 2, padx=3, pady=8)
            Entry(hsv, textvariable=var, width=5).grid(row=0, column=i * 2 + 1, padx=3, pady=8)

        self.audio_label = Label(right, text="", fg="#e5e7eb", bg="#111827", font=("Consolas", 9), justify="left", anchor="w", padx=10, pady=8)
        self.audio_label.pack(fill=tk.X, pady=6)
        self.debug = Label(right, text="", fg="#e5e7eb", bg="#111827", font=("Consolas", 9), justify="left", anchor="w", padx=10, pady=10)
        self.debug.pack(fill=tk.X, pady=6)

    def set_state(self, state, colour, text):
        self.state = state
        self.status.config(text=state, fg=colour)
        self.reason.config(text=text)

    # FI: Vapauta aiempi kamera ennen uutta avausyritystä.
    # EN: Release the previous camera before attempting to open a new one.
    def reconnect_camera(self):
        try:
            if self.cam:
                self.cam.release()
        except Exception:
            pass
        self.cam, self.cam_backend, self.cam_source, self.cam_error = open_camera()
        self.refresh_audio_label()
        if self.cam:
            self.set_state("ARMED" if self.roi else "SET ROI", "#38bdf8", f"Camera OK: {self.cam_backend} {self.cam_source}")
        else:
            self.set_state("CAMERA ERROR", "#f87171", self.cam_error or "Could not open camera")

    # FI: Näytä laitteiden tila ja koneen nimi paikallisessa käyttöliittymässä.
    # EN: Show device status and the machine name in the local interface.
    def refresh_audio_label(self):
        cam = f"Camera: {'OK' if self.cam else 'ERROR'} | {self.cam_backend} {self.cam_source}"
        aud = f"Audio: {'OK' if self.audio.available() else 'ERROR'} | {self.audio.input_status()}"
        host = f"Host: {socket.gethostname()}"
        self.audio_label.config(text=f"{cam}\n{aud}\n{host}")

    # FI: Värin vaihto täyttää kuusi HSV-kenttää esiasetuksesta ja ottaa arvot heti käyttöön.
    # EN: Selecting a colour fills the six HSV fields from its preset and applies them immediately.
    def choose_colour(self, name):
        p = COLOUR_PRESETS[name]
        for var, val in zip((self.h1, self.s1, self.v1), p["lower"]):
            var.set(str(val))
        for var, val in zip((self.h2, self.s2, self.v2), p["upper"]):
            var.set(str(val))
        self.apply_settings()

    def apply_settings(self, silent=False):
        try:
            # FI: Rajaa sävy OpenCV:n välille 0–179 sekä kylläisyys ja kirkkausarvo välille 0–255.
            # EN: Clamp hue to OpenCV's range of 0–179 and saturation and value to 0–255.
            self.hsv_lower = (max(0, min(179, int(self.h1.get()))), max(0, min(255, int(self.s1.get()))), max(0, min(255, int(self.v1.get()))))
            self.hsv_upper = (max(0, min(179, int(self.h2.get()))), max(0, min(255, int(self.s2.get()))), max(0, min(255, int(self.v2.get()))))
            self.min_match_value = max(0.001, float(self.min_match.get()))
            self.min_blob_value = max(0, int(self.min_blob.get()))
            self.stop_missing_value = max(0.05, float(self.stop_missing.get()))
            self.save_config()
            if not silent:
                self.set_state("ARMED" if self.roi else "SET ROI", "#38bdf8", "Settings applied.")
        except Exception as e:
            self.set_state("SETTING ERROR", "#f87171", str(e))

    # FI: Asetustiedostoon tallennetaan rajaus, tunnistusrajat ja käyttöliittymän valinnat.
    # EN: The settings file stores the ROI, detection thresholds and interface choices.
    def save_config(self):
        data = {
            "roi": self.roi,
            "colour": self.colour.get(),
            "hsv_lower": self.hsv_lower,
            "hsv_upper": self.hsv_upper,
            "min_match": self.min_match_value,
            "min_blob": self.min_blob_value,
            "stop_missing": self.stop_missing_value,
            "monitor": self.monitor.get(),
            "show_mask": self.show_mask.get(),
        }
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load_config(self):
        # FI: Ensimmäisellä käynnistyksellä käytetään oletuksia, jos asetustiedostoa ei vielä ole.
        # EN: On first launch, defaults are used if the settings file does not exist yet.
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.roi = tuple(d["roi"]) if d.get("roi") else None
            # FI: Puuttuville asetuksille käytetään oletusarvoja, jotta myös vanhempi asetustiedosto voidaan lukea.
            # EN: Missing settings use defaults so older configuration files can still be read.
            self.colour.set(d.get("colour", DEFAULT_COLOUR))
            lo = d.get("hsv_lower", self.hsv_lower)
            hi = d.get("hsv_upper", self.hsv_upper)
            for var, val in zip((self.h1, self.s1, self.v1), lo):
                var.set(str(val))
            for var, val in zip((self.h2, self.s2, self.v2), hi):
                var.set(str(val))
            self.min_match.set(str(d.get("min_match", MIN_MATCH_PERCENT)))
            self.min_blob.set(str(d.get("min_blob", MIN_BLOB_AREA_PIXELS)))
            self.stop_missing.set(str(d.get("stop_missing", STOP_AFTER_MISSING_SECONDS)))
            self.monitor.set(bool(d.get("monitor", START_MONITORING_ON_LAUNCH)))
            self.show_mask.set(bool(d.get("show_mask", SHOW_MASK_OVERLAY_ON_LAUNCH)))
        except Exception:
            logging.exception("Could not load config")

    # FI: Uuden rajauksen piirtäminen hiirellä aloitetaan vain äänityksen ulkopuolella.
    # EN: Start drawing a new region with the mouse only while recording is inactive.
    def mouse_down(self, event):
        if self.audio.recording():
            return
        self.drawing = True
        self.draw_start = (event.x, event.y)
        self.draw_roi = (event.x, event.y, 0, 0)

    def mouse_drag(self, event):
        if self.drawing:
            x0, y0 = self.draw_start
            self.draw_roi = (x0, y0, event.x - x0, event.y - y0)

    def mouse_up(self, event):
        self.drawing = False
        x0, y0 = self.draw_start
        # FI: Muunna vetosuunta suorakulmioksi, jonka leveys ja korkeus ovat positiivisia.
        # EN: Normalize any drag direction into a rectangle with positive width and height.
        x, y = min(x0, event.x), min(y0, event.y)
        w, h = abs(event.x - x0), abs(event.y - y0)
        if w < MIN_ROI_SIZE or h < MIN_ROI_SIZE:
            self.set_state("ROI ERROR", "#f87171", f"ROI too small. Minimum {MIN_ROI_SIZE} px.")
            return
        self.roi = (x, y, w, h)
        self.draw_roi = None
        self.visible_frames = 0
        self.wait_clear = False
        self.save_config()
        self.set_state("ARMED", "#38bdf8", "ROI saved. Waiting for colour.")

    def current_roi(self):
        return self.draw_roi if self.drawing and self.draw_roi else self.roi

    # FI: HSV erottaa värisävyn kylläisyydestä ja kirkkausarvosta. Tunnistus rajaa kaikki kolme.
    # EN: HSV separates hue from saturation and value. The detector thresholds all three channels.
    def mask_for_roi(self, roi_img):
        hsv = cv2.cvtColor(roi_img, cv2.COLOR_BGR2HSV)
        lo, hi = np.array(self.hsv_lower, np.uint8), np.array(self.hsv_upper, np.uint8)
        if self.hsv_lower[0] <= self.hsv_upper[0]:
            mask = cv2.inRange(hsv, lo, hi)
        else:
            # FI: Nollan yli jatkuva sävyväli muodostetaan kahdesta maskista yhdistämällä niiden osumat.
            # EN: A hue range that crosses zero uses two masks combined into one.
            m1 = cv2.inRange(hsv, np.array((self.hsv_lower[0], self.hsv_lower[1], self.hsv_lower[2]), np.uint8), np.array((179, self.hsv_upper[1], self.hsv_upper[2]), np.uint8))
            m2 = cv2.inRange(hsv, np.array((0, self.hsv_lower[1], self.hsv_lower[2]), np.uint8), np.array((self.hsv_upper[0], self.hsv_upper[1], self.hsv_upper[2]), np.uint8))
            mask = cv2.bitwise_or(m1, m2)
        # FI: Morfologinen avaus poistaa pieniä pisteitä ja sulku täyttää pieniä aukkoja.
        # EN: Morphological opening removes small specks and closing fills small holes.
        if MORPH_KERNEL_SIZE > 1:
            k = np.ones((MORPH_KERNEL_SIZE, MORPH_KERNEL_SIZE), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        return mask

    def detect(self):
        if self.frame is None or not self.roi:
            return False, 0.0, 0, None
        # FI: Rajaa esikatselukuvasta valittu alue. Tyhjä rajaus ei tuota tunnistustulosta.
        # EN: Crop the selected region from the preview frame. An empty crop cannot produce a match.
        x, y, w, h = self.roi
        crop = self.frame[y:y + h, x:x + w]
        if crop.size == 0:
            return False, 0.0, 0, None
        mask = self.mask_for_roi(crop)
        # FI: Tunnistus vaatii riittävän osumaprosentin ja riittävän suuren yhtenäisen värialueen.
        # EN: Detection requires both a high enough match percentage and a large enough connected colour region.
        pct = cv2.countNonZero(mask) * 100.0 / float(mask.shape[0] * mask.shape[1])
        n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, 8)
        blob = int(np.max(stats[1:, cv2.CC_STAT_AREA])) if n > 1 else 0
        return pct >= self.min_match_value and blob >= self.min_blob_value, pct, blob, mask

    # FI: Ryhmittele WAV-tiedostot päivittäin ja lisää nimeen millisekunnit sekä siistitty värin nimi.
    # EN: Group WAV files by date and include milliseconds and the sanitized colour name in each filename.
    def new_audio_path(self):
        now = dt.datetime.now()
        folder = os.path.join(SAVE_ROOT, now.strftime("%Y-%m-%d"))
        os.makedirs(folder, exist_ok=True)
        name = f"{now.strftime('%Y-%m-%d_%H-%M-%S_%f')[:-3]}_{safe_name(self.colour.get())}.wav"
        return os.path.join(folder, name)

    def start_recording(self):
        path = self.new_audio_path()
        try:
            self.audio.start(path)
        except Exception as e:
            self.set_state("AUDIO ERROR", "#f87171", str(e))
            return
        # FI: Aloita kestoseuranta ja talleta ensimmäisen tunnistuksen mittaustiedot käynnistyksen onnistuttua.
        # EN: After startup succeeds, begin timing and save the first detection measurements.
        self.rec_started_monotonic = time.time()
        self.peak_match = self.start_match = self.match_pct
        self.peak_blob = self.start_blob = self.blob_area
        self.sum_match = self.match_pct
        self.samples = 1
        self.missing_since = None
        self.set_state("RECORDING", "#ef4444", f"Recording:\n{path}")

    def stop_recording(self, reason="colour_missing"):
        # FI: Pysäytä äänitys, lisää yhteenveto lokiin ja valmistele käyttöliittymän tilailmoitus.
        # EN: Stop recording, append a summary to the log and prepare the interface status message.
        result = self.audio.stop()
        self.last_file = result["path"]
        avg = self.sum_match / self.samples if self.samples else 0.0
        self.write_log(result, reason, avg)
        note = ""
        if result["fallback_used"]:
            note += f"\nNote: used fallback WAV subtype {result['subtype']}."
        if result["dropped"]:
            note += f"\nWarning: dropped audio blocks {result['dropped']}."
        if result["error"]:
            note += f"\nAudio warning: {result['error']}"
        # FI: Siirry odottamaan värin poistumista ennen seuraavan äänityksen sallimista.
        # EN: Wait for the colour to clear before allowing another recording.
        self.wait_clear = True
        self.clear_frames = 0
        self.visible_frames = 0
        self.set_state("WAIT CLEAR", "#fbbf24", f"Saved:\n{self.last_file}\nDuration {result['duration']:.2f}s{note}")

    # FI: Lisää tallenteesta yksi CSV-rivi samaan kansioon kuin WAV-tiedosto.
    # EN: Append one CSV row for the recording in the same folder as the WAV file.
    def write_log(self, result, stop_reason, avg_match):
        folder = os.path.dirname(result["path"])
        date = dt.datetime.now().strftime("%Y-%m-%d")
        log_path = os.path.join(folder, f"recordings_{date}.csv")
        # FI: Lokirivi sisältää aikaleimat, tiedostopolun, tunnistustiedot ja käytetyn laitteiston tiedot.
        # EN: The log row includes timestamps, the file path, detection data and device details.
        row = {
            "start": result["started_at"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] if result["started_at"] else "",
            "end": result["stopped_at"].strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] if result["stopped_at"] else "",
            "duration_s": f"{result['duration']:.3f}",
            "file": os.path.basename(result["path"]),
            "path": result["path"],
            "stop_reason": stop_reason,
            "colour": self.colour.get(),
            "hsv_lower": self.hsv_lower,
            "hsv_upper": self.hsv_upper,
            "roi": self.roi,
            "start_match_pct": f"{self.start_match:.3f}",
            "peak_match_pct": f"{self.peak_match:.3f}",
            "avg_match_pct": f"{avg_match:.3f}",
            "start_blob_px": self.start_blob,
            "peak_blob_px": self.peak_blob,
            "sample_rate": AUDIO_SAMPLE_RATE,
            "channels": AUDIO_CHANNELS,
            "subtype": result["subtype"],
            "fallback_used": result["fallback_used"],
            "frames": result["frames"],
            "dropped_blocks": result["dropped"],
            "host": socket.gethostname(),
            "camera_backend": self.cam_backend,
            "camera_source": self.cam_source,
            "shutdown_interrupted": self.interrupted_shutdown,
            "error": result["error"],
        }
        # FI: Kirjoita sarakeotsikot vain uuteen tai tyhjään CSV-tiedostoon.
        # EN: Write the column headers only for a new or empty CSV file.
        exists = os.path.exists(log_path) and os.path.getsize(log_path) > 0
        with open(log_path, "a", encoding=CSV_ENCODING, newline="") as f:
            writer = csv.DictWriter(f, fieldnames=row.keys(), delimiter=CSV_DELIMITER)
            if not exists:
                writer.writeheader()
            writer.writerow(row)

    # FI: Käsittele yhdellä päivityksellä joko käynnissä oleva äänitys, uudelleenviritys tai uusi laukaisu.
    # EN: On each update, handle the active recording, rearming, or a new trigger.
    def process_logic(self):
        if not self.roi:
            self.set_state("SET ROI", "#94a3b8", "Draw ROI around the colour mark position.")
            return None
        # FI: Valvonnan tauko ohittaa tunnistuksen käsittelyn. Tämä haara ei sulje käynnissä olevaa äänivirtaa.
        # EN: Pausing monitoring skips detection processing. This branch does not close an active audio stream.
        if not self.monitor.get():
            self.set_state("PAUSED", "#f59e0b", "Monitoring disabled.")
            return None

        visible, pct, blob, mask = self.detect()
        self.visible, self.match_pct, self.blob_area = visible, pct, blob

        # FI: Äänityksen aikana kerätään mittaustietoja ja seurataan, kuinka kauan väri on ollut poissa.
        # EN: During recording, collect measurements and track how long the colour has been absent.
        if self.audio.recording():
            self.peak_match = max(self.peak_match, pct)
            self.peak_blob = max(self.peak_blob, blob)
            self.sum_match += pct
            self.samples += 1
            if visible:
                self.missing_since = None
                self.set_state("RECORDING", "#ef4444", f"Colour visible. Recording:\n{self.audio.path}")
            else:
                now = time.time()
                # FI: Säilytä ensimmäisen katoamishavainnon aika, kunnes väri näkyy jälleen tai äänitys loppuu.
                # EN: Keep the first missing timestamp until the colour reappears or recording stops.
                self.missing_since = self.missing_since or now
                missing = now - self.missing_since
                duration = now - self.rec_started_monotonic if self.rec_started_monotonic else 0
                self.set_state("STOPPING", "#fbbf24", f"Colour missing {missing:.2f}s / {self.stop_missing_value:.2f}s")
                if missing >= self.stop_missing_value and duration >= MIN_RECORD_SECONDS:
                    self.stop_recording()
            return mask

        # FI: Äänitys voi käynnistyä uudelleen vasta kun kohdeväri on puuttunut riittävän monelta peräkkäiseltä päivityskierrokselta.
        # EN: Another recording can start only after enough consecutive updates without the target colour.
        if self.wait_clear:
            if visible:
                self.clear_frames = 0
                self.set_state("WAIT CLEAR", "#fbbf24", "Waiting for colour to disappear cleanly before rearming.")
            else:
                self.clear_frames += 1
                if self.clear_frames >= POST_STOP_CLEAR_FRAMES:
                    self.wait_clear = False
                    self.set_state("ARMED", "#38bdf8", "Rearmed.")
            return mask

        # FI: Peräkkäisten osumien vaatimus vähentää yksittäisistä kuvista johtuvia turhia äänityksiä.
        # EN: Requiring consecutive matches reduces spurious recordings caused by a single frame.
        if visible:
            self.visible_frames += 1
            if self.visible_frames >= START_CONFIRM_FRAMES:
                self.start_recording()
            else:
                self.set_state("CONFIRMING", "#fbbf24", f"Visible {self.visible_frames}/{START_CONFIRM_FRAMES} frames.")
        else:
            self.visible_frames = 0
            self.set_state("ARMED", "#38bdf8", "Waiting for target colour.")
        return mask

    # FI: Piirrä maski ja tilatiedot esikatselukopioon, jotta merkinnät eivät vaikuta värintunnistukseen.
    # EN: Draw the mask and status on a preview copy so overlays do not affect colour detection.
    def draw_display(self, mask):
        if self.frame is None:
            img = np.zeros((UI_HEIGHT, UI_WIDTH, 3), np.uint8)
            cv2.putText(img, "NO CAMERA", (30, UI_HEIGHT // 2), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            return img
        img = self.frame.copy()
        # FI: Sävytä vain maskiin osuneet pikselit punaisiksi ja sekoita ne alkuperäiseen kuvaan.
        # EN: Tint only matching mask pixels red and blend them with the original image.
        if self.show_mask.get() and mask is not None and self.roi:
            x, y, w, h = self.roi
            roi_img = img[y:y + h, x:x + w]
            red = roi_img.copy()
            red[mask > 0] = (0, 0, 255)
            img[y:y + h, x:x + w] = cv2.addWeighted(roi_img, 0.65, red, 0.35, 0)
        r = self.current_roi()
        # FI: Piirrä rajaus myös hiirtä vedettäessä, silloinkin kun leveys tai korkeus on väliaikaisesti negatiivinen.
        # EN: Draw the region during a drag even when its width or height is temporarily negative.
        if r:
            x, y, w, h = r
            if w < 0:
                x, w = x + w, -w
            if h < 0:
                y, h = y + h, -h
            cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 0), 2)
        lines = [
            f"State: {self.state}",
            f"Colour: {self.colour.get()}",
            f"Match: {self.match_pct:.2f}% / {self.min_match_value:.2f}%",
            f"Blob: {self.blob_area}px / {self.min_blob_value}px",
            f"Recording: {'YES' if self.audio.recording() else 'NO'}",
        ]
        cv2.rectangle(img, (5, 5), (390, 112), (20, 20, 20), -1)
        for i, line in enumerate(lines):
            cv2.putText(img, line, (15, 27 + i * 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return img

    # FI: Näytä vianmääritystä varten rajaus, HSV-rajat, osumamittarit ja viimeisin tallennuspolku.
    # EN: Show the ROI, HSV thresholds, match measurements and last recording path for troubleshooting.
    def update_debug(self):
        roi = self.roi or "none"
        self.debug.config(text=(
            f"ROI: {roi}\n"
            f"HSV: {self.hsv_lower} -> {self.hsv_upper}\n"
            f"Visible: {self.visible}\n"
            f"Match: {self.match_pct:.3f}% | Blob: {self.blob_area}px\n"
            f"Visible frames: {self.visible_frames}/{START_CONFIRM_FRAMES}\n"
            f"Stop missing: {self.stop_missing_value:.2f}s\n"
            f"Last file: {self.last_file or 'none'}"
        ))

    # FI: Lue kamera, käsittele tunnistus ja päivitä Tkinterin esikatselu samalla kierroksella.
    # EN: Read the camera, run detection and update the Tkinter preview in the same cycle.
    def update_loop(self):
        try:
            if self.cam and self.cam.isOpened():
                ok, raw = self.cam.read()
                # FI: Päivitä esikatselukuva vain onnistuneesta luvusta. Virhetilanteessa viimeisin kuva säilyy.
                # EN: Update the preview frame only after a successful read. On a read failure, keep the last frame.
                if ok and raw is not None:
                    self.raw = raw
                    self.frame = cv2.resize(raw, (UI_WIDTH, UI_HEIGHT))
            mask = self.process_logic() if self.frame is not None and self.audio.available() else None
            display = self.draw_display(mask)
            # FI: Muunna BGR-kuva Pillow-kirjaston tarvitsemaan RGBA-muotoon ennen näyttämistä.
            # EN: Convert the BGR frame to RGBA for Pillow before displaying it.
            rgba = cv2.cvtColor(display, cv2.COLOR_BGR2RGBA)
            tk_img = ImageTk.PhotoImage(Image.fromarray(rgba))
            # FI: Säilytä viittaus PhotoImage-olioon, jotta Tkinter-kuva pysyy näkyvissä.
            # EN: Keep a reference to the PhotoImage so the image remains visible in Tkinter.
            self.canvas.imgtk = tk_img
            if self.canvas_img is None:
                self.canvas_img = self.canvas.create_image(0, 0, anchor=tk.NW, image=tk_img)
            else:
                self.canvas.itemconfig(self.canvas_img, image=tk_img)
            self.update_debug()
        except Exception as e:
            logging.exception("Update loop error")
            self.set_state("ERROR", "#f87171", str(e))
        # FI: Ajasta seuraava päivityskierros myös silloin, kun edellisellä kierroksella tuli virhe.
        # EN: Schedule the next update even if the previous cycle encountered an error.
        self.root.after(LOOP_DELAY_MS, self.update_loop)

    # FI: Päätä mahdollinen äänitys, vapauta kamera ja sulje ikkuna.
    # EN: Finish any active recording, release the camera and close the window.
    def shutdown(self):
        try:
            if self.audio.recording():
                self.interrupted_shutdown = True
                self.stop_recording(reason="shutdown")
        except Exception:
            logging.exception("Shutdown recording stop failed")
        try:
            if self.cam:
                self.cam.release()
        except Exception:
            pass
        self.root.destroy()


# FI: Kytke ikkunan sulkeminen hallittuun lopetukseen ennen tapahtumasilmukan käynnistämistä.
# EN: Connect window closure to orderly shutdown before starting the event loop.
if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.shutdown)
    root.mainloop()
