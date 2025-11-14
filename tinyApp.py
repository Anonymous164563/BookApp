import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk, ImageDraw
import colorsys
import requests
import sqlite3
from io import BytesIO
from tkintermapview import TkinterMapView 
import subprocess
import threading
import traceback
import geocoder

# ------------------- 🎨 THEME -------------------
BG_TOP = "#004E64"       # Deep teal
BG_BOTTOM = "#008080"    # Teal
ACCENT = "#FF6EC7"       # Pink accent
BTN_TEXT = "#FFFFFF"
TEXT_COLOR = "#FFFFFF"

FONT_MAIN = ("Helvetica", 12)
FONT_TITLE = ("Helvetica", 16, "bold")

# ------------------- 💾 DATABASE -------------------
def init_db():
    conn = sqlite3.connect("booknook.db")
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            author TEXT,
            isbn TEXT,
            cover_url TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

# ------------------- GRADIENT HELPERS -------------------
def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

def create_gradient_image(width, height, top_color, bottom_color):
    width = max(width, 2)
    height = max(height, 2)
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)

    top_rgb = hex_to_rgb(top_color)
    bot_rgb = hex_to_rgb(bottom_color)

    top_hls = colorsys.rgb_to_hls(*(c / 255 for c in top_rgb))
    bot_hls = colorsys.rgb_to_hls(*(c / 255 for c in bot_rgb))

    for y in range(height):
        ratio = y / (height - 1)
        h = top_hls[0] + (bot_hls[0] - top_hls[0]) * ratio
        l = top_hls[1] + (bot_hls[1] - top_hls[1]) * ratio
        s = top_hls[2] + (bot_hls[2] - top_hls[2]) * ratio
        r, g, b = [int(c * 255) for c in colorsys.hls_to_rgb(h, l, s)]
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    return ImageTk.PhotoImage(img)

# ------------------- SEARCH -------------------
def search_books(query):
    url = f"https://openlibrary.org/search.json?q={query}"
    response = requests.get(url)
    data = response.json()
    results = []
    for doc in data.get("docs", [])[:20]:
        title = doc.get("title", "Unknown Title")
        author = ", ".join(doc.get("author_name", ["Unknown"]))
        isbn = doc.get("isbn", ["N/A"])[0]
        cover_id = doc.get("cover_i")
        cover_url = f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg" if cover_id else None
        results.append((title, author, isbn, cover_url))
    return results

# ------------------- BASE PAGE -------------------
class BasePage(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.bg_label = tk.Label(self)
        self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)
        self.gradient_image = None
        self.bind("<Configure>", self._on_resize)
        self.after(100, self.apply_gradient)

    def apply_gradient(self):
        width = self.winfo_width() or 420
        height = self.winfo_height() or 780
        img = create_gradient_image(width, height, BG_TOP, BG_BOTTOM)
        self.bg_label.configure(image=img)
        self.bg_label.image = img
        self.gradient_image = img

    def _on_resize(self, event):
        self.apply_gradient()

# ------------------- HOME PAGE -------------------
class HomePage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.cover_images = []
        self.results = []

        # Search bar
        search_frame = tk.Frame(self, bg=BG_TOP, padx=5, pady=5)
        search_frame.pack(pady=10)
        entry_frame = tk.Frame(search_frame, bg=ACCENT, bd=2)
        entry_frame.pack(side="left", padx=5)
        self.query_var = tk.StringVar()
        tk.Entry(entry_frame, textvariable=self.query_var, font=FONT_MAIN, width=23,
                 bd=0, relief="flat", bg="#000000", fg="#FFFFFF", insertbackground="#FFFFFF").pack(padx=2, pady=2)
        tk.Button(search_frame, text="🔍", bg=ACCENT, fg=BTN_TEXT, font=("Helvetica", 14),
                  relief="flat", command=self.search_books).pack(side="left", padx=2)

        # Genre dropdown
        genre_frame = tk.Frame(self, bg=BG_BOTTOM, padx=5, pady=5)
        genre_frame.pack(pady=5)
        tk.Label(genre_frame, text="Genre:", font=FONT_MAIN, bg=BG_BOTTOM, fg=TEXT_COLOR).pack(side="left")
        self.genre_var = tk.StringVar(value="All")
        genres = ["All", "Teen & YA", "Kids", "Fantasy", "Sci-Fi", "Romance"]
        self.genre_menu = ttk.Combobox(genre_frame, textvariable=self.genre_var, values=genres,
                                       state="readonly", width=15)
        self.genre_menu.pack(side="left", padx=5)
        self.genre_menu.bind("<<ComboboxSelected>>", lambda e: self.filter_books())

        # Scrollable grid
        container = tk.Frame(self, bg=BG_BOTTOM)
        container.pack(fill="both", expand=True, pady=5)
        self.canvas = tk.Canvas(container, bg=BG_BOTTOM, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = tk.Frame(self.canvas, bg=BG_BOTTOM)
        self.scroll_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def search_books(self):
        query = self.query_var.get().strip()
        if not query:
            messagebox.showwarning("Missing input", "Enter a book title, author, or ISBN.")
            return
        self.results = search_books(query)
        self.display_books(self.results)

    def display_books(self, books):
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        self.cover_images.clear()
        cols = 3
        for i, (title, author, isbn, cover_url) in enumerate(books):
            row, col = divmod(i, cols)
            frame = tk.Frame(self.scroll_frame, bd=2, relief="ridge")
            frame.grid(row=row, column=col, padx=6, pady=6)
            img = create_gradient_image(100, 200, BG_TOP, BG_BOTTOM)
            bg_label = tk.Label(frame, image=img)
            bg_label.image = img
            bg_label.place(x=0, y=0, relwidth=1, relheight=1)
            if cover_url:
                try:
                    response = requests.get(cover_url, timeout=5)
                    img_cover = Image.open(BytesIO(response.content)).resize((80, 120))
                    photo = ImageTk.PhotoImage(img_cover)
                    self.cover_images.append(photo)
                    tk.Label(frame, image=photo, bg=BG_BOTTOM).pack()
                except:
                    tk.Label(frame, text="No Image", bg=BG_BOTTOM, fg=TEXT_COLOR).pack()
            else:
                tk.Label(frame, text="No Image", bg=BG_BOTTOM, fg=TEXT_COLOR).pack()
            tk.Label(frame, text=title, wraplength=100, bg=BG_BOTTOM, fg=TEXT_COLOR,
                     font=("Helvetica", 10, "bold")).pack(pady=2)
            tk.Label(frame, text=author, wraplength=100, bg=BG_BOTTOM, fg="#bbbbbb",
                     font=("Helvetica", 9)).pack()

    def filter_books(self):
        if not self.results:
            return
        genre = self.genre_var.get()
        filtered = self.results
        if genre != "All":
            filtered = [b for b in filtered if genre.lower() in b[0].lower() or genre.lower() in b[1].lower()]
        self.display_books(filtered)

# ------------------- SAVED BOOKS PAGE -------------------
class SavedBooksPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent)
        tk.Label(self, text="Saved Books Page", font=FONT_TITLE, fg=TEXT_COLOR, bg=ACCENT).pack(pady=20)

# ------------------- FAVORITES PAGE -------------------
class FavoritesPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent)
        tk.Label(self, text="Favorites Page", font=FONT_TITLE, fg=TEXT_COLOR, bg=ACCENT).pack(pady=20)

# ------------------- CHAT PAGE -------------------
class ChatPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        tk.Label(self, text="Chat", font=FONT_TITLE, fg=TEXT_COLOR, bg=ACCENT).pack(pady=12)
        self.chat_box = ScrolledText(
            self, wrap=tk.WORD, width=50, height=18, state="disabled",
            font=FONT_MAIN, bg=BG_BOTTOM, fg="#FFFFFF", insertbackground="#FFFFFF",
            relief="flat", bd=0
        )
        self.chat_box.pack(padx=10, pady=(0, 6), fill="both", expand=True)
        input_frame = tk.Frame(self, bg=BG_BOTTOM, bd=0)
        input_frame.pack(fill="x", padx=10, pady=8)
        self.entry_var = tk.StringVar()
        self.entry = tk.Entry(input_frame, textvariable=self.entry_var, font=FONT_MAIN,
                              bg="#222222", fg="#FFFFFF", insertbackground="#FFFFFF", relief="flat", bd=0)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry.bind("<Return>", self._on_send)
        send_btn = tk.Button(input_frame, text="Send", command=self._on_send,
                             bg=ACCENT, fg=BTN_TEXT, relief="flat", bd=0)
        send_btn.pack(side="right")
        tk.Button(self, text="Clear Chat", bg=ACCENT, fg=BTN_TEXT, relief="flat", bd=0,
                  command=self.clear_chat).pack(pady=5)
        self.load_history()

    def clear_chat(self):
        self.chat_box.config(state="normal")
        self.chat_box.delete("1.0", "end")
        self.chat_box.config(state="disabled")
        conn = sqlite3.connect("booknook.db")
        cur = conn.cursor()
        cur.execute("DELETE FROM messages")
        conn.commit()
        conn.close()

    def _append_message(self, role, content):
        self.chat_box.configure(state="normal")
        prefix = "You: " if role == "user" else "Bot: "
        self.chat_box.insert(tk.END, f"{prefix}{content}\n\n")
        self.chat_box.see(tk.END)
        self.chat_box.configure(state="disabled")
        conn = sqlite3.connect("booknook.db")
        cur = conn.cursor()
        cur.execute("INSERT INTO messages (role, content) VALUES (?, ?)", (role, content))
        conn.commit()
        conn.close()

    def load_history(self):
        conn = sqlite3.connect("booknook.db")
        cur = conn.cursor()
        cur.execute("SELECT role, content FROM messages ORDER BY id ASC")
        rows = cur.fetchall()
        conn.close()
        self.chat_box.configure(state="normal")
        for role, content in rows:
            prefix = "You: " if role == "user" else "Bot: "
            self.chat_box.insert(tk.END, f"{prefix}{content}\n\n")
        self.chat_box.configure(state="disabled")
        self.chat_box.see(tk.END)

    def _on_send(self, event=None):
        text = self.entry_var.get().strip()
        if not text: return
        self.entry_var.set("")
        self._append_message("user", text)
        threading.Thread(target=self._reply_worker, args=(text,), daemon=True).start()

    def _reply_worker(self, user_text):
        try:
            reply = self.free_ai_reply(user_text) or "No response."
        except Exception as e:
            reply = f"Error: {e}"
        self.after(0, lambda: self._append_message("bot", reply))

    def free_ai_reply(self, user_text):
        try:
            command = ["ollama", "run", "llama2", user_text]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            if result.returncode != 0:
                return f"(model error) {result.stderr.strip()[:200]}"
            return result.stdout.strip()
        except FileNotFoundError:
            return "Local model runner not found."
        except subprocess.TimeoutExpired:
            return "Model call timed out."
        except Exception as e:
            return f"Unexpected error: {e}"

# ------------------- MAP PAGE -------------------
# ------------------- MAP PAGE (FIXED) -------------------
# ------------------- MAP PAGE (REWRITTEN) -------------------
class MapPage(BasePage):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        tk.Label(self, text="Nearby Libraries", font=FONT_TITLE, fg=TEXT_COLOR, bg=ACCENT).pack(pady=5)

        # Main frame
        main_frame = tk.Frame(self, bg=BG_BOTTOM)
        main_frame.pack(padx=10, pady=10, fill="both", expand=True)

        # Map frame
        map_frame = tk.Frame(main_frame, bg=BG_BOTTOM)
        map_frame.pack(side="left", fill="both", expand=True)

        # Initialize map
        self.map_widget = TkinterMapView(map_frame, corner_radius=0)
        self.map_widget.pack(fill="both", expand=True)
        self.map_widget.update()  # force render

        # Listbox for library names
        self.listbox = tk.Listbox(main_frame, width=25, font=("Helvetica", 10))
        self.listbox.pack(side="right", fill="y", padx=5)
        self.listbox.bind("<<ListboxSelect>>", self.on_select_library)

        # Button to locate libraries
        tk.Button(
            self, text="Find Libraries Near Me", bg=ACCENT, fg=BTN_TEXT,
            font=FONT_MAIN, command=self.locate_and_load_libraries
        ).pack(pady=10)

        self.user_marker = None
        self.library_markers = []
        self.libraries = []

        # Default fallback location
        self.default_location = (39.2904, -76.6122)  # Baltimore
        self.map_widget.set_position(*self.default_location)
        self.map_widget.set_zoom(12)

        # Auto-load nearby libraries after startup
        self.after(500, self.locate_and_load_libraries)

    def locate_and_load_libraries(self):
        """Locate user and fetch nearby libraries."""
        try:
            g = geocoder.ip("me")
            if g.ok:
                user_lat, user_lon = g.latlng
            else:
                raise Exception()
        except:
            messagebox.showwarning("Location Error", "Could not detect your location. Using default.")
            user_lat, user_lon = self.default_location

        self.map_widget.set_position(user_lat, user_lon)
        self.map_widget.set_zoom(13)
        self.map_widget.update()

        # Add user location marker
        if self.user_marker:
            self.user_marker.delete()
        self.user_marker = self.map_widget.set_marker(
            user_lat, user_lon, text="You are here",
            marker_color_circle="blue", marker_color_outside="white"
        )

        # Fetch libraries in background
        threading.Thread(target=self._fetch_libraries_thread, args=(user_lat, user_lon), daemon=True).start()

    def _fetch_libraries_thread(self, lat, lon):
        self.libraries = self.fetch_nearby_libraries(lat, lon)
        # Schedule marker creation on main thread
        self.after(0, self._add_library_markers)
        self.after(0, self._populate_listbox)

    def fetch_nearby_libraries(self, lat, lon, limit=10):
        """Fetch nearby libraries using OpenStreetMap Nominatim API."""
        url = "https://nominatim.openstreetmap.org/search"
        params = {
        "q": "library",
        "format": "json",
        "limit": limit,
        "bounded": 1,
        "viewbox": f"{lon-0.02},{lat+0.02},{lon+0.02},{lat-0.02}"
    }

        try:
            response = requests.get(url, params=params, timeout=5, headers={"User-Agent":"BookNookApp"})
            data = response.json()
        except:
            return []

        libraries = []
        for item in data:
            try:
                libraries.append({
                    "name": item.get("display_name", "Library"),
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"])
                })
            except:
                continue

        return libraries


    def _add_library_markers(self):
        """Add markers for all fetched libraries."""
        # Delete previous library markers
        for marker in self.library_markers:
            marker.delete()
        self.library_markers.clear()

        # Add library markers
        for lib in self.libraries:
            if lib.get("lat") and lib.get("lon"):
                marker = self.map_widget.set_marker(
                    lib["lat"], lib["lon"], text=lib["name"],
                    marker_color_circle="green", marker_color_outside="white",
                    command=lambda l=lib: messagebox.showinfo("Library Info", f"{l['name']}")
                )
                self.library_markers.append(marker)

    def _populate_listbox(self):
        self.listbox.delete(0, tk.END)
        for lib in self.libraries:
            self.listbox.insert(tk.END, lib["name"])

    def on_select_library(self, event):
        if not self.listbox.curselection():
            return
        index = self.listbox.curselection()[0]
        lib = self.libraries[index]
        self.map_widget.set_position(lib["lat"], lib["lon"])
        self.map_widget.set_zoom(15)
        self.map_widget.update()


# ------------------- MAIN APP -------------------
class BookNookApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("📚 BookNook Finder")
        self.geometry("420x780")
        self.resizable(False, False)
        init_db()
        self.container = tk.Frame(self)
        self.container.pack(fill="both", expand=True)
        self.frames = {}
        for F in (HomePage, SavedBooksPage, MapPage, FavoritesPage, ChatPage):
            page_name = F.__name__
            frame = F(self.container, self)
            self.frames[page_name] = frame
            frame.place(relx=0, rely=0, relwidth=1, relheight=0.9)
        self.create_navbar()
        self.show_frame("HomePage")

    def show_frame(self, page_name):
        self.frames[page_name].tkraise()

    def create_navbar(self):
        nav = tk.Frame(self, bg=BG_TOP, height=60)
        nav.pack(side="bottom", fill="x")
        buttons = [("🔍", "HomePage"), ("📖", "SavedBooksPage"), ("📍", "MapPage"),
                   ("❤️", "FavoritesPage"), ("💬", "ChatPage")]
        for icon, page in buttons:
            btn = tk.Button(nav, text=icon, font=("Arial", 16), bg=BG_TOP, fg=BTN_TEXT,
                            bd=0, activebackground=ACCENT, activeforeground=BTN_TEXT,
                            command=lambda p=page: self.show_frame(p))
            btn.pack(side="left", expand=True, fill="both")

# ------------------- RUN -------------------
if __name__ == "__main__":
    app = BookNookApp()
    app.mainloop()
