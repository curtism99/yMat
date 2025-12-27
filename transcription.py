import os
import json
import shutil
import tempfile
import subprocess
import threading
import requests
import uuid
from datetime import datetime
from tkinter import (
    Tk, filedialog, messagebox, Text, Scrollbar, RIGHT, Y, END,
    Button, Label, Frame, Entry, PanedWindow, BOTH, X, LEFT, DoubleVar, Scale
)
from dotenv import load_dotenv
import pygame

# ---------- CONFIG ---------- #
load_dotenv()
API_KEY = os.getenv("GROQ_API_KEY")
API_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
HISTORY_FILE = "transcription_history.json"
AUDIO_DIR = "audio_storage"
os.makedirs(AUDIO_DIR, exist_ok=True)

pygame.mixer.init()

# ---------- CORE FUNCTIONS ---------- #
def convert_to_wav(input_path):
    temp_wav = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    subprocess.run(
        ["ffmpeg", "-y", "-i", input_path, "-acodec", "pcm_s16le", "-ar", "44100", temp_wav.name],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True
    )
    return temp_wav.name

def transcribe_audio(file_path):
    headers = {"Authorization": f"Bearer {API_KEY}"}
    with open(file_path, "rb") as audio_file:
        files = {"file": audio_file}
        data = {"model": "whisper-large-v3"}
        response = requests.post(API_URL, headers=headers, files=files, data=data)
    if response.status_code == 200:
        return response.json().get("text", "")
    else:
        raise Exception(f"Groq API Error {response.status_code}: {response.text}")

# ---------- HISTORY MANAGEMENT ---------- #
def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

def add_to_history(text, audio_path=""):
    history = load_history()
    entry = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "from": "",
        "text": text,
        "audio_file": audio_path
    }
    history.insert(0, entry)
    save_history(history)
    return entry

# ---------- UI HELPERS ---------- #
def update_status(text):
    status_label.config(text=text)
    root.update_idletasks()

def spinner_loop():
    spinner_chars = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    i = 0
    while spinner_running[0]:
        spinner_label.config(text=spinner_chars[i % len(spinner_chars)])
        root.update_idletasks()
        i += 1
        root.after(100)

def start_spinner():
    spinner_running[0] = True
    threading.Thread(target=spinner_loop, daemon=True).start()

def stop_spinner():
    spinner_running[0] = False
    spinner_label.config(text="")

# ---------- TRANSCRIPTION FLOW ---------- #
def run_transcription(file_path):
    try:
        start_spinner()
        update_status("Converting audio file...")
        converted = convert_to_wav(file_path) if file_path.lower().endswith(".aac") else file_path
        update_status("Uploading to Groq AI...")
        transcription = transcribe_audio(converted)
        stop_spinner()
        update_status("Done ✅")

        output_box.config(state="normal")
        output_box.delete("1.0", END)
        output_box.insert(END, transcription)
        output_box.config(state="disabled")

        filename = f"voice_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}{os.path.splitext(file_path)[1]}"
        dest_path = os.path.join(AUDIO_DIR, filename)
        shutil.copy(file_path, dest_path)

        add_to_history(transcription, dest_path)
        refresh_sidebar()
        messagebox.showinfo("Success", "Transcription completed and saved to history!")

        if file_path.lower().endswith(".aac"):
            os.remove(converted)
    except Exception as e:
        stop_spinner()
        update_status("Error ❌")
        messagebox.showerror("Error", str(e))

def open_file_and_transcribe():
    file_path = filedialog.askopenfilename(
        title="Select Audio File",
        filetypes=(("Audio Files", "*.aac *.mp3 *.wav *.m4a *.ogg *.webm"), ("All Files", "*.*"))
    )
    if not file_path:
        return
    threading.Thread(target=run_transcription, args=(file_path,), daemon=True).start()

# ---------- SIDEBAR MANAGEMENT ---------- #
sort_descending = [True]
selected_index = [-1]

def delete_entry(entry_id):
    history = load_history()
    updated_history = []
    deleted = None
    for h in history:
        if h.get("id") == entry_id:
            deleted = h
            continue
        updated_history.append(h)
    if deleted:
        confirm = messagebox.askyesno("Delete", f"Delete entry from {deleted['timestamp']}?")
        if confirm:
            audio_path = deleted.get("audio_file")
            if audio_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except Exception:
                    pass
            save_history(updated_history)
            refresh_sidebar()
            output_box.config(state="normal")
            output_box.delete("1.0", END)
            output_box.config(state="disabled")
    else:
        messagebox.showinfo("Not Found", "Entry not found or already deleted.")

def delete_audio_file(entry_id):
    history = load_history()
    target_entry = None
    for h in history:
        if h.get("id") == entry_id:
            target_entry = h
            break
    if not target_entry:
        messagebox.showinfo("Not Found", "Entry not found or already deleted.")
        return
    audio_path = target_entry.get("audio_file", "")
    if not audio_path or not os.path.exists(audio_path):
        messagebox.showinfo("No Audio", "No audio file linked or already deleted.")
        return
    confirm = messagebox.askyesno("Delete Audio", f"Delete linked audio file?\n\n{audio_path}")
    if not confirm:
        return
    try:
        os.remove(audio_path)
        target_entry["audio_file"] = ""
        save_history(history)
        refresh_sidebar()
        messagebox.showinfo("Audio Deleted", "Audio file deleted successfully.")
    except Exception as e:
        messagebox.showerror("Error", f"Failed to delete file:\n{e}")

def sort_history_toggle(event=None):
    sort_descending[0] = not sort_descending[0]
    refresh_sidebar()

def highlight_row(idx):
    for row in sidebar_rows:
        row.configure(bg="#333333")
        for child in row.winfo_children():
            if isinstance(child, Label) or isinstance(child, Entry):
                child.configure(bg="#333333", fg="#dddddd")
    if 0 <= idx < len(sidebar_rows):
        row = sidebar_rows[idx]
        row.configure(bg="#2d4a75")
        for child in row.winfo_children():
            if isinstance(child, Label):
                child.configure(bg="#2d4a75", fg="#ffffff")
            elif isinstance(child, Entry):
                child.configure(bg="#3b5a85", fg="#ffffff", insertbackground="#ffffff")

def refresh_sidebar():
    for widget in sidebar_list.winfo_children():
        widget.destroy()
    history = load_history()
    for h in history:
        if "id" not in h:
            h["id"] = str(uuid.uuid4())
    save_history(history)
    history.sort(key=lambda x: datetime.strptime(x["timestamp"], "%Y-%m-%d %H:%M:%S"),
                 reverse=sort_descending[0])
    header = Frame(sidebar_list, bg="#2c2c2c")
    header.pack(fill=X, padx=3, pady=(0, 2))
    lbl_sort = Label(header, text=f"Date / Time {'▼' if sort_descending[0] else '▲'}",
                     bg="#2c2c2c", fg="#bbbbbb", font=("Segoe UI", 9, "bold"),
                     width=18, anchor="w")
    lbl_sort.pack(side=LEFT, padx=3)
    lbl_sort.bind("<Button-1>", sort_history_toggle)
    Label(header, text="From", bg="#2c2c2c", fg="#bbbbbb",
          font=("Segoe UI", 9, "bold"), width=12, anchor="w").pack(side=LEFT, padx=3)
    Label(header, text="", bg="#2c2c2c", width=4).pack(side=LEFT)

    global sidebar_rows
    sidebar_rows = []

    for idx, entry in enumerate(history):
        row = Frame(sidebar_list, bg="#333333")
        row.pack(fill=X, padx=2, pady=1)
        sidebar_rows.append(row)

        ts_label = Label(row, text=entry["timestamp"], bg="#333333", fg="#dddddd", anchor="w", width=18)
        ts_label.pack(side=LEFT, padx=3)

        from_var = Entry(row, width=12, bg="#444444", fg="#ffffff", insertbackground="#ffffff", relief="flat")
        from_var.insert(0, entry.get("from", ""))
        from_var.pack(side=LEFT, padx=3)

        def save_from_field(event, entry_id=entry["id"], entry_var=from_var):
            all_history = load_history()
            for h in all_history:
                if h.get("id") == entry_id:
                    h["from"] = entry_var.get()
                    break
            save_history(all_history)

        from_var.bind("<FocusOut>", save_from_field)

        del_btn = Button(row, text="🗑", bg="#444444", fg="#ff5555", relief="flat",
                         command=lambda eid=entry["id"]: delete_entry(eid))
        del_btn.pack(side=LEFT, padx=4)

        del_audio_btn = Button(row, text="🎵✖", bg="#444444", fg="#ffaa00", relief="flat",
                               command=lambda eid=entry["id"]: delete_audio_file(eid))
        del_audio_btn.pack(side=LEFT, padx=2)

        def select_transcript(event=None, index=idx):
            highlight_row(index)
            e = history[index]
            output_box.config(state="normal")
            output_box.delete("1.0", END)
            output_box.insert(END, e["text"])
            output_box.config(state="disabled")
            selected_index[0] = index
            audio_path = e.get("audio_file", "")
            if audio_path and os.path.exists(audio_path):
                load_audio(audio_path)
            else:
                current_audio_path[0] = None
                play_pause_btn.config(text="▶ Play")
                seek_var.set(0)

        ts_label.bind("<Button-1>", select_transcript)
        from_var.bind("<Return>", lambda e, i=idx: select_transcript(index=i))

# ---------- AUDIO PLAYBACK ---------- #
current_audio_path = [None]
is_playing = [False]
audio_length_secs = [0]

def load_audio(path):
    try:
        pygame.mixer.music.load(path)
        current_audio_path[0] = path
        is_playing[0] = False
        play_pause_btn.config(text="▶ Play")
        seek_var.set(0)
    except Exception as e:
        messagebox.showerror("Audio Load Error", f"Could not load audio: {e}")

def toggle_play_pause():
    if not current_audio_path[0]:
        messagebox.showinfo("No Audio", "No audio file linked for this transcription.")
        return
    if not is_playing[0]:
        pygame.mixer.music.play()
        is_playing[0] = True
        play_pause_btn.config(text="❚❚ Pause")
        update_seek_loop()
    else:
        pygame.mixer.music.pause()
        is_playing[0] = False
        play_pause_btn.config(text="▶ Play")

def update_seek_loop():
    if is_playing[0]:
        pos_ms = pygame.mixer.music.get_pos()
        if pos_ms >= 0:
            val = seek_var.get()
            if val < 100:
                seek_var.set(val + 1)
        root.after(500, update_seek_loop)

def change_volume(event=None):
    vol = volume_var.get()
    pygame.mixer.music.set_volume(vol)

# ---------- MAIN UI ---------- #
root = Tk()
root.title("Groq Whisper Transcriber")
root.geometry("950x600")
root.configure(bg="#1e1e1e")

top_frame = Frame(root, bg="#1e1e1e")
top_frame.pack(fill=X, pady=5)
Button(top_frame, text="Select Audio File", command=open_file_and_transcribe,
       bg="#0078d7", fg="white", relief="flat", font=("Segoe UI", 10, "bold")).pack(side=LEFT, padx=10)

status_label = Label(top_frame, text="Idle", font=("Segoe UI", 10), bg="#1e1e1e", fg="#bbbbbb")
status_label.pack(side=LEFT, padx=10)
spinner_label = Label(top_frame, text="", font=("Consolas", 14), bg="#1e1e1e", fg="#cccccc")
spinner_label.pack(side=LEFT)

font_size = [11]
def change_font(delta):
    font_size[0] = max(8, min(30, font_size[0] + delta))
    output_box.config(font=("Consolas", font_size[0]))

Button(top_frame, text="A+", command=lambda: change_font(+1),
       bg="#333333", fg="white", relief="flat", width=3).pack(side="right", padx=5)
Button(top_frame, text="A−", command=lambda: change_font(-1),
       bg="#333333", fg="white", relief="flat", width=3).pack(side="right", padx=5)

paned = PanedWindow(root, orient="horizontal", sashwidth=4, bg="#2c2c2c")
paned.pack(fill=BOTH, expand=True)

sidebar = Frame(paned, width=320, bg="#2c2c2c")
sidebar.pack_propagate(False)
sidebar_list = Frame(sidebar, bg="#2c2c2c")
sidebar_list.pack(fill=BOTH, expand=True)
paned.add(sidebar)

main_frame = Frame(paned, bg="#1e1e1e")
scrollbar_main = Scrollbar(main_frame)
scrollbar_main.pack(side=RIGHT, fill=Y)
output_box = Text(main_frame, wrap="word", yscrollcommand=scrollbar_main.set,
                  bg="#1e1e1e", fg="#f0f0f0", insertbackground="#ffffff",
                  font=("Consolas", 11), state="disabled")
output_box.pack(expand=True, fill="both", padx=10, pady=5)
scrollbar_main.config(command=output_box.yview)

# --- Footer (Audio Controls) ---
footer = Frame(main_frame, bg="#1e1e1e")
footer.pack(fill=X, side="bottom", padx=10, pady=(0,5))

play_pause_btn = Button(footer, text="▶ Play", bg="#444444", fg="white", relief="flat", width=8, command=toggle_play_pause)
play_pause_btn.pack(side=LEFT, padx=5)

seek_var = DoubleVar()
seek_slider = Scale(footer, variable=seek_var, from_=0, to=100, orient="horizontal",
                    bg="#1e1e1e", fg="#dddddd", troughcolor="#333333", highlightthickness=0,
                    length=300)
seek_slider.pack(side=LEFT, padx=5)

volume_var = DoubleVar(value=0.8)
volume_label = Label(footer, text="Vol", bg="#1e1e1e", fg="#bbbbbb")
volume_label.pack(side=LEFT, padx=(20,2))
volume_slider = Scale(footer, variable=volume_var, from_=0.0, to=1.0, orient="horizontal",
                     resolution=0.01, bg="#1e1e1e", fg="#dddddd", troughcolor="#333333",
                     highlightthickness=0, length=100, command=change_volume)
volume_slider.pack(side=LEFT, padx=5)

paned.add(main_frame)

spinner_running = [False]
sidebar_rows = []
refresh_sidebar()

root.mainloop()
