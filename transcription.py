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
    Button, Label, Frame, Entry, PanedWindow, BOTH, X, LEFT
)
from dotenv import load_dotenv

# ---------- CONFIG ---------- #
load_dotenv()
API_KEY = os.getenv("GROQ_API_KEY")
API_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
HISTORY_FILE = "transcription_history.json"
os.makedirs("audio_storage", exist_ok=True)
AUDIO_DIR = "audio_storage"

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

        # Convert if AAC
        converted = convert_to_wav(file_path) if file_path.lower().endswith(".aac") else file_path
        update_status("Uploading to Groq AI...")

        # Transcribe audio
        transcription = transcribe_audio(converted)
        stop_spinner()
        update_status("Done ✅")

        # Display transcription
        output_box.config(state="normal")
        output_box.delete("1.0", END)
        output_box.insert(END, transcription)
        output_box.config(state="disabled")

        # Copy and store audio file
        filename = f"voice_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}{os.path.splitext(file_path)[1]}"
        dest_path = os.path.join("audio_storage", filename)
        shutil.copy(file_path, dest_path)

        # Add transcription + audio file reference
        add_to_history(transcription, dest_path)
        refresh_sidebar()
        
        messagebox.showinfo("Success", "Transcription completed and saved to history!")

        # Clean up temp file if created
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
    """Delete a transcription entry and its linked audio by unique ID."""
    history = load_history()
    updated_history = []

    deleted = None
    for h in history:
        if h.get("id") == entry_id:
            deleted = h
            continue  # skip adding this entry to the new list
        updated_history.append(h)

    if deleted:
        confirm = messagebox.askyesno(
            "Delete",
            f"Delete entry from {deleted['timestamp']}?"
        )
        if confirm:
            # Remove linked audio file if it exists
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
    """Delete the saved audio file linked to a specific transcription entry by its unique ID."""
    history = load_history()
    target_entry = None

    # Find the matching entry by id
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

    confirm = messagebox.askyesno(
        "Delete Audio",
        f"Delete linked audio file?\n\n{audio_path}"
    )
    if not confirm:
        return

    try:
        os.remove(audio_path)
        target_entry["audio_file"] = ""   # clear the path
        save_history(history)
        refresh_sidebar()
        messagebox.showinfo("Audio Deleted", "Audio file deleted successfully.")
    except Exception as e:
        messagebox.showerror("Error", f"Failed to delete file:\n{e}")


def sort_history_toggle(event=None):
    sort_descending[0] = not sort_descending[0]
    refresh_sidebar()


def highlight_row(idx):
    # reset all rows
    for row in sidebar_rows:
        row.configure(bg="#333333")
        for child in row.winfo_children():
            if isinstance(child, Label) or isinstance(child, Entry):
                child.configure(bg="#333333", fg="#dddddd")
    # highlight selected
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

    # Sorting
    history.sort(key=lambda x: datetime.strptime(x["timestamp"], "%Y-%m-%d %H:%M:%S"),
                 reverse=sort_descending[0])

    # Header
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

    # Rows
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

        del_btn = Button(
            row, 
            text="🗑", 
            bg="#444444", 
            fg="#ff5555", 
            relief="flat",
            command=lambda eid=entry["id"]: delete_entry(eid))
        del_btn.pack(side=LEFT, padx=4)
        
        del_audio_btn = Button(
            row, 
            text="🎵✖", 
            bg="#444444", 
            fg="#ffaa00", 
            relief="flat",
            command=lambda eid=entry["id"]: delete_audio_file(eid))
        del_audio_btn.pack(side=LEFT, padx=2)

        def select_transcript(event=None, index=idx):
            highlight_row(index)
            output_box.config(state="normal")
            output_box.delete("1.0", END)
            output_box.insert(END, history[index]["text"])
            output_box.config(state="disabled")
            selected_index[0] = index

        ts_label.bind("<Button-1>", select_transcript)
        from_var.bind("<Return>", lambda e, i=idx: select_transcript(index=i))


# ---------- MAIN UI ---------- #
root = Tk()
root.title("Groq Whisper Transcriber")
root.geometry("950x600")
root.configure(bg="#1e1e1e")

top_frame = Frame(root, bg="#1e1e1e")
top_frame.pack(fill=X, pady=5)
Button(top_frame, text="Select Audio File", command=open_file_and_transcribe,
       bg="#0078d7", fg="white", relief="flat", font=("Segoe UI", 10, "bold")).pack(side=LEFT, padx=10)


def delete_all_audio_files():
    """Deletes all audio files in the storage folder."""
    if not os.path.exists(AUDIO_DIR):
        messagebox.showinfo("Audio Folder Missing", "No audio_storage folder found.")
        return

    confirm = messagebox.askyesno("Delete All Audio", 
        "Are you sure you want to delete ALL stored audio files? This cannot be undone.")
    if not confirm:
        return

    deleted_count = 0
    for f in os.listdir(AUDIO_DIR):
        path = os.path.join(AUDIO_DIR, f)
        try:
            if os.path.isfile(path):
                os.remove(path)
                deleted_count += 1
        except Exception:
            pass

    # Update JSON to clear audio paths
    history = load_history()
    for entry in history:
        entry["audio_file"] = ""
    save_history(history)
    refresh_sidebar()

    messagebox.showinfo("Done", f"Deleted {deleted_count} audio file(s).")

# Add button in the toolbar
Button(top_frame, text="🧹 Clear Audio", command=delete_all_audio_files,
       bg="#333333", fg="#ffaa00", relief="flat", font=("Segoe UI", 9, "bold")).pack(side=LEFT, padx=10)


status_label = Label(top_frame, text="Idle", font=("Segoe UI", 10), bg="#1e1e1e", fg="#bbbbbb")
status_label.pack(side=LEFT, padx=10)
spinner_label = Label(top_frame, text="", font=("Consolas", 14), bg="#1e1e1e", fg="#cccccc")
spinner_label.pack(side=LEFT)
# inside top_frame (to the right side)
font_size = [11]  # store as list for mutability

def change_font(delta):
    font_size[0] = max(8, min(30, font_size[0] + delta))  # clamp between 8–30
    output_box.config(font=("Consolas", font_size[0]))

Button(top_frame, text="A+", command=lambda: change_font(+1),
       bg="#333333", fg="white", relief="flat", width=3).pack(side="right", padx=5)
Button(top_frame, text="A−", command=lambda: change_font(-1),
       bg="#333333", fg="white", relief="flat", width=3).pack(side="right", padx=5)

paned = PanedWindow(root, orient="horizontal", sashwidth=4, bg="#2c2c2c")
paned.pack(fill=BOTH, expand=True)

sidebar = Frame(paned, width=320, bg="#2c2c2c")
sidebar.pack_propagate(False)
sidebar_scroll = Scrollbar(sidebar)
sidebar_scroll.pack(side=RIGHT, fill=Y)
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
paned.add(main_frame)

spinner_running = [False]
sidebar_rows = []
refresh_sidebar()

root.mainloop()
