import os
import ctypes
from datetime import datetime
from PIL import ImageGrab
import sqlite3
import psutil
import re
import time
import webbrowser
from urllib.parse import quote_plus
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from google import genai
from google.genai import types
from pydantic import BaseModel

FOLDER = Path(__file__).parent
DB = FOLDER / "maxi.db"
load_dotenv(FOLDER / ".env")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

app = FastAPI()
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

with closing(sqlite3.connect(DB)) as db, db:
    db.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, role TEXT, text TEXT)")


def make_content(role, text):
    return types.Content(role=role, parts=[types.Part(text=text)])


def get_history():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT role, text FROM messages ORDER BY id DESC LIMIT 20").fetchall()
    return [make_content(role, text) for role, text in reversed(rows)]


def save_chat(question, answer):
    with closing(sqlite3.connect(DB)) as db, db:
        db.executemany(
            "INSERT INTO messages (role, text) VALUES (?, ?)",
            [("user", question), ("model", answer)],
        )


class Message(BaseModel):
    message: str


@app.get("/")
def home():
    return FileResponse(FOLDER / "index.html")

APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "chrome": "chrome.exe",
}


def open_app(message):
    command = message.lower().strip(" .!?")
    for name, program in APPS.items():
        if command == "open " + name:
            try:
                os.startfile(program)
                return "Opening " + name + "."
            except OSError:
                return "I could not open " + name + "."
    return None
with closing(sqlite3.connect(DB)) as db, db:
    db.execute("CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, text TEXT, due REAL)")


def set_reminder(message):
    command = message.strip(" .!?")
    match = re.fullmatch(r"remind me in (\d+|one) (minute|hour)s? to (.+)", command, re.IGNORECASE)
    if not match:
        return None
    number, unit, task = match.groups()
    amount = 1 if number.lower() == "one" else int(number)
    seconds = amount * (3600 if unit.lower() == "hour" else 60)
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("INSERT INTO reminders (text, due) VALUES (?, ?)", (task, time.time() + seconds))
    return f"Okay, I will remind you to {task} in {amount} {unit.lower()}(s)."


@app.get("/reminders/due")
def due_reminders():
    now = time.time()
    with closing(sqlite3.connect(DB)) as db, db:
        rows = db.execute("SELECT text FROM reminders WHERE due <= ?", (now,)).fetchall()
        db.execute("DELETE FROM reminders WHERE due <= ?", (now,))
    return {"reminders": [row[0] for row in rows]}
SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com",
}


def open_website(message):
    command = message.strip(" .!?")
    command = re.sub(r"^please ", "", command, flags=re.IGNORECASE)

    for name, address in SITES.items():
        if command.lower() == "open " + name:
            webbrowser.open(address)
            return "Opening " + name + "."

    searches = [
        ("YouTube", "https://www.youtube.com/results?search_query=",
         r"(?:(?:open )?youtube (?:and )?(?:search(?: for)?|play)|search youtube for)(?: (.*))?"),
        ("YouTube", "https://www.youtube.com/results?search_query=",
         r"play (.+) on youtube"),
        ("Google", "https://www.google.com/search?q=",
         r"(?:(?:open )?google (?:and )?search(?: for)?|search google for|search for)(?: (.*))?"),
    ]

    for site, address, pattern in searches:
        match = re.fullmatch(pattern, command, re.IGNORECASE)
        if match:
            query = match.group(1)
            if not query:
                return "What should I search for on " + site + "?"
            webbrowser.open(address + quote_plus(query))
            return "Searching " + site + " for " + query + "."

    return None
def find_files(message):
    command = message.strip(" .!?")
    match = re.fullmatch(r"(?:find my|find file) (.+)", command, re.IGNORECASE)
    if not match:
        return None

    word = match.group(1).lower()
    home = Path.home()
    found = []
    started = time.time()

    for base in (home, home / "OneDrive"):
        for folder in ("Desktop", "Documents", "Downloads"):
            for root, folders, files in os.walk(base / folder):
                folders[:] = [f for f in folders if not f.startswith(".") and f != "__pycache__"]
                for name in files:
                    if word in name.lower():
                        found.append(name + "  (in " + Path(root).name + ")")
                if len(found) >= 10 or time.time() - started > 10:
                    break
            if len(found) >= 10 or time.time() - started > 10:
                break
        if len(found) >= 10 or time.time() - started > 10:
            break

    if not found:
        return "I could not find a file name containing " + word + "."
    return "Here is what I found:\n" + "\n".join(found[:10])
with closing(sqlite3.connect(DB)) as db, db:
    db.execute("CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, text TEXT)")


def get_facts():
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT text FROM facts ORDER BY id").fetchall()
    return "\n".join(row[0] for row in rows)


def remember(message):
    command = message.strip(" .!?")
    if command.lower() == "forget that":
        with closing(sqlite3.connect(DB)) as db, db:
            count = db.execute("DELETE FROM facts WHERE id = (SELECT MAX(id) FROM facts)").rowcount
        return "I removed the last saved fact." if count else "There is nothing to forget."   

    if command.lower() == "what do you remember":
        facts = get_facts()
        return "I remember:\n" + facts if facts else "I have no saved facts yet."

    match = re.fullmatch(r"(remember that|forget about) (.+)", command, re.IGNORECASE)
    if not match:
        return None

    action, text = match.groups()
    with closing(sqlite3.connect(DB)) as db, db:
        if action.lower() == "remember that":
            db.execute("INSERT INTO facts (text) VALUES (?)", (text,))
            return "Okay, I will remember that " + text + "."
        count = db.execute("DELETE FROM facts WHERE instr(lower(text), ?) > 0", (text.lower(),)).rowcount
    return f"I removed {count} saved fact(s) about {text}."
def pc_control(message):
    action = message.lower().strip(" .!?")
    keys = {"volume up": 0xAF, "volume down": 0xAE, "mute": 0xAD}
    if action in keys:
        for _ in range(1 if action == "mute" else 5):
            ctypes.windll.user32.keybd_event(keys[action], 0, 0, 0)
            ctypes.windll.user32.keybd_event(keys[action], 0, 2, 0)
        return "Done: " + action + "."
    if action in ("screenshot", "take a screenshot"):
        folder = Path.home() / "Pictures" / "MAXI"
        folder.mkdir(parents=True, exist_ok=True)
        ImageGrab.grab().save(folder / f"shot-{datetime.now():%Y%m%d-%H%M%S}.png")
        return "Screenshot saved in " + str(folder)
    return None
NOTES = Path.home() / "Documents" / "MAXI Notes"


def write_document(title, content):
    NOTES.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9 _-]", "", title).strip()[:40] or "note"
    path = NOTES / f"{safe} {datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(content, encoding="utf-8")
    os.startfile(path)
    return "Saved and opened: " + path.name + "\nFolder: Documents\\MAXI Notes"
def declare(tool_name, description, **inputs):
    return {
        "name": tool_name,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": {key: {"type": kind} for key, kind in inputs.items()},
            "required": list(inputs),
        },
    }


TOOLS = types.Tool(function_declarations=[
    declare("open_app", "Open an app or website. Use it whenever an app would help with what the user wants to do, for example calculator for calculations or notepad for writing notes", name="string"),
    declare("web_search", "Search. site must be google or youtube", site="string", query="string"),
    declare("set_reminder", "Set a reminder after some minutes", minutes="integer", task="string"),
    declare("find_files", "Find files by a word in the file name", word="string"),
    declare("open_file", "Open a document, picture or video by a word in its file name", word="string"),
    declare("pc_control", "Control the PC. action must be volume up, volume down, mute or screenshot", action="string"),
    declare("write_document", "ALWAYS use this when the user asks to write, draft, make or create any text such as a letter, essay, email, note, plan or code, or says save or notepad. Put the complete text in content. Never write the text in the chat reply", title="string", content="string"),
])


def run_tool(name, args):
    if name == "open_app":
        command = "open " + args["name"]
        return open_app(command) or open_website(command) or "I could not find " + args["name"] + "."
    if name == "web_search":
        return open_website(f"search {args['site'].lower()} for {args['query']}")
    if name == "set_reminder":
        return set_reminder(f"remind me in {int(args['minutes'])} minutes to {args['task']}")
    if name == "find_files":
        return find_files("find file " + args["word"])
    if name == "open_file":
        return open_file(args["word"])
    if name == "pc_control":
        return pc_control(args["action"])
    if name == "write_document":
        return write_document(args["title"], args["content"])
    return None
@app.post("/chat")
def chat(data: Message):
    result = open_app(data.message) or set_reminder(data.message) or open_website(data.message) or find_files(data.message) or remember(data.message) or pc_control(data.message)
    if result:
        return {"reply": result}

    models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
    contents = get_history() + [make_content("user", data.message)]
    response = None

    for model in models:
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction="You are MAXI, a helpful assistant. Keep answers short. When the user wants an action, call one tool for each thing they ask. If the user asks you to write or create any text, always call write_document with the full text. Never paste long writing into the chat. Never claim you did something without calling a tool. Facts the user saved:\n" + get_facts(),                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                    tools=[TOOLS],
                ),
            )
            print("Answered by:", model)
            break
        except Exception as error:
            print("AI error from", model, ":", error)

    if response is None:
        return {"reply": "All AI models are busy or unavailable. Please try again in a few minutes."}

    if response.function_calls:
        call = response.function_calls[0]
        print("Tool:", call.name, call.args)
        return {"reply": run_tool(call.name, call.args) or "I could not do that."}

    reply = response.text or "Sorry, I did not understand."
    save_chat(data.message, reply)
    return {"reply": reply}

@app.get("/stats")
def stats():
    battery = psutil.sensors_battery()
    return {
        "CPU": psutil.cpu_percent(interval=0.5),
        "Memory": psutil.virtual_memory().percent,
        "Storage": psutil.disk_usage("C:\\").percent,
        "Battery": battery.percent if battery else None,
    }