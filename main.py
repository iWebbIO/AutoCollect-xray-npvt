import os
import re
import json
import asyncio
import threading
import time
import tkinter as tk
from tkinter import filedialog
from datetime import datetime, timezone
from urllib.request import getproxies
from urllib.parse import urlparse
import customtkinter as ctk
from telethon import TelegramClient, events, errors

# --- Constants & Config Handling ---
CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "api_id": "",
    "api_hash": "",
    "download_dir": os.path.join(os.getcwd(), "downloads_npvt"), # Use absolute path
    "log_dir": os.path.join(os.getcwd(), "v2ray_logs"), # Use absolute path
    "target_extension": ".npvt",
    "use_system_proxy": True,  # Default to using system proxy
    "last_run": 0
}

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class ConfigManager:
    @staticmethod
    def load():
        if not os.path.exists(CONFIG_FILE):
            ConfigManager.save(DEFAULT_CONFIG)
            return DEFAULT_CONFIG
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except json.JSONDecodeError:
            ConfigManager.save(DEFAULT_CONFIG)
            return DEFAULT_CONFIG

    @staticmethod
    def save(data):
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f, indent=4)

# --- Background Telegram Worker ---
class TelegramWorker(threading.Thread):
    def __init__(self, app, config):
        super().__init__()
        self.app = app
        self.config = config
        self.client = None
        self.loop = asyncio.new_event_loop()
        self.running = False
        self.v2ray_pattern = r'(vmess|vless|trojan|ss|hy2|tuic)://[a-zA-Z0-9\-\_\=\+\?\&\%\.\@\:]+'

    def log(self, message):
        self.app.update_log(message)

    def get_proxy_settings(self):
        """Detects and formats system proxy for Telethon."""
        if not self.config.get("use_system_proxy"):
            return None
        
        try:
            # getproxies() checks env vars (HTTP_PROXY) and system settings
            system_proxies = getproxies()
            proxy_url = system_proxies.get('https', system_proxies.get('http'))

            if not proxy_url:
                self.log("[i] System proxy enabled, but none found. Connecting directly.")
                return None

            parsed = urlparse(proxy_url)
            proxy_type_map = {'http': 'http', 'https': 'http', 'socks5': 'socks5', 'socks4': 'socks4'}
            proxy_type = proxy_type_map.get(parsed.scheme.lower())

            if not proxy_type:
                self.log(f"[-] Unsupported proxy scheme: {parsed.scheme}. Ignoring.")
                return None

            proxy_dict = {
                'proxy_type': proxy_type,
                'addr': parsed.hostname,
                'port': parsed.port,
            }
            if parsed.username:
                proxy_dict['username'] = parsed.username
            if parsed.password:
                proxy_dict['password'] = parsed.password

            self.log(f"[*] Using system proxy: {parsed.scheme}://{parsed.hostname}:{parsed.port}")
            return proxy_dict

        except Exception as e:
            self.log(f"[-] Error detecting system proxy: {e}")
            return None

    def run(self):
        asyncio.set_event_loop(self.loop)
        self.running = True
        while self.running:
            try:
                self.loop.run_until_complete(self.start_client())
            except Exception as e:
                self.log(f"[-] Critical Worker Error: {e}")
            
            if self.running:
                self.log("[!] Connection lost. Reconnecting in 5s...")
                time.sleep(5)
        self.app.reset_ui_state()

    async def catch_up(self):
        last_run_ts = self.config.get("last_run", 0)
        now_ts = datetime.now(timezone.utc).timestamp()
        
        if last_run_ts == 0:
            # First run or reset: mark now as the start point, don't fetch history
            self.config["last_run"] = now_ts
            ConfigManager.save(self.config)
            return

        last_run_date = datetime.fromtimestamp(last_run_ts, tz=timezone.utc)
        self.log(f"[i] Checking for missed messages since {last_run_date.strftime('%Y-%m-%d %H:%M:%S')}...")

        try:
            dialogs = await self.client.get_dialogs()
            for dialog in dialogs:
                msgs = []
                # iter_messages yields from newest to oldest by default
                async for msg in self.client.iter_messages(dialog.id):
                    if msg.date < last_run_date:
                        break
                    msgs.append(msg)
                
                if msgs:
                    self.log(f"[i] Processing {len(msgs)} missed messages from {dialog.name or dialog.id}...")
                    # Process from oldest to newest
                    for msg in reversed(msgs):
                        await self.process_message(msg)
        except Exception as e:
            self.log(f"[-] Error during catch-up: {e}")
        
        self.config["last_run"] = datetime.now(timezone.utc).timestamp()
        ConfigManager.save(self.config)
        self.log("[i] Catch-up complete.")

    async def start_client(self):
        api_id = self.config.get("api_id")
        api_hash = self.config.get("api_hash")
        proxy = self.get_proxy_settings()

        if not api_id or not api_hash:
            self.log("[-] Error: API ID or Hash missing in Settings.")
            self.running = False
            return

        try:
            self.client = TelegramClient('gui_session', int(api_id), api_hash, proxy=proxy)
            self.log("[i] Connecting to Telegram...")
            await self.client.connect()

            if not await self.client.is_user_authorized():
                # Handle login flow
                phone = self.app.ask_input("Login", "Enter your phone number (e.g., +123...):")
                if not phone: return
                await self.client.send_code_request(phone)
                code = self.app.ask_input("Verification", "Enter the code you received:")
                if not code: return
                try:
                    await self.client.sign_in(phone, code)
                except errors.SessionPasswordNeededError:
                    pw = self.app.ask_input("2FA Password", "Enter your Two-Step Verification Password:", show="*")
                    if not pw: return
                    await self.client.sign_in(password=pw)

            self.log("[+] Logged in successfully!")
            
            await self.catch_up()
            
            self.log(f"[+] Listening for {self.config['target_extension']} files...")
            
            @self.client.on(events.NewMessage(incoming=True))
            async def handler(event): await self.process_message(event)

            await self.client.run_until_disconnected()
        except errors.FloodWaitError as e:
            self.log(f"[-] FloodWait: Sleeping for {e.seconds}s")
            await asyncio.sleep(e.seconds)
        except Exception as e:
            self.log(f"[-] Client Error: {e}")
        finally:
            if self.client: await self.client.disconnect()

    async def stop(self):
        self.config["last_run"] = datetime.now(timezone.utc).timestamp()
        ConfigManager.save(self.config)
        self.running = False
        if self.client and self.client.is_connected():
            await self.client.disconnect()
            self.log("[-] Disconnected.")

    async def process_message(self, event):
        try:
            msg_date = event.date.astimezone()
            # Scan for V2Ray
            if event.raw_text:
                configs = [word for word in event.raw_text.split() if re.match(self.v2ray_pattern, word)]
                if configs: self.save_v2ray_configs(configs, event.chat_id, msg_date)
            # Download Files
            if event.file and event.file.name and event.file.name.lower().endswith(self.config.get("target_extension", ".npvt").lower()):
                await self.download_file(event, msg_date)
        except Exception as e:
            self.log(f"[-] Error processing message: {e}")

    def save_v2ray_configs(self, configs, chat_id, msg_date):
        log_dir = self.config.get("log_dir")
        os.makedirs(log_dir, exist_ok=True)
        file_path = os.path.join(log_dir, f"{msg_date:%Y-%m-%d}.txt")
        try:
            with open(file_path, 'a', encoding='utf-8') as f:
                f.write('\n'.join(configs) + '\n')
            self.log(f"[+] Saved {len(configs)} configs from ChatID {chat_id}")
        except Exception as e: self.log(f"[-] Error saving configs: {e}")

    async def download_file(self, event, msg_date):
        base_dl_dir = self.config.get("download_dir")
        date_folder = f"{msg_date.year}-{msg_date.month}-{msg_date.day}"
        target_dir = os.path.join(base_dl_dir, date_folder)
        os.makedirs(target_dir, exist_ok=True)
        self.log(f"[*] Found {event.file.name}. Downloading to {date_folder}...")
        try:
            path = await event.download_media(file=os.path.join(target_dir, event.file.name))
            self.log(f"[+] Saved: {path}")
        except Exception as e: self.log(f"[-] Download failed: {e}")

# --- Main GUI Class ---
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Telethon Auto-Downloader")
        self.geometry("750x550")
        self.config = ConfigManager.load()
        self.worker = None
        self.grid_columnconfigure(1, weight=1); self.grid_rowconfigure(0, weight=1)
        self.create_sidebar(); self.create_main_area()

    def create_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=140, corner_radius=0)
        self.sidebar.grid(row=0, column=0, rowspan=4, sticky="nsew")
        self.sidebar.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(self.sidebar, text="MW AutoCollect", font=ctk.CTkFont(size=20, weight="bold")).grid(row=0, column=0, padx=20, pady=(20, 10))
        self.start_btn = ctk.CTkButton(self.sidebar, text="Start Bot", command=self.toggle_bot, fg_color="green")
        self.start_btn.grid(row=1, column=0, padx=20, pady=10)
        self.status_label = ctk.CTkLabel(self.sidebar, text="Status: Stopped", text_color="gray")
        self.status_label.grid(row=2, column=0, padx=20, pady=10)

    def create_main_area(self):
        self.tabview = ctk.CTkTabview(self, width=500)
        self.tabview.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")
        self.tabview.add("Logs"); self.tabview.add("Settings")
        self.log_box = ctk.CTkTextbox(self.tabview.tab("Logs"), width=400, state="disabled")
        self.log_box.pack(fill="both", expand=True, padx=10, pady=10)
        self.create_settings_form()

    def create_settings_form(self):
        settings_frame = self.tabview.tab("Settings")
        settings_frame.grid_columnconfigure(1, weight=1)

        # API ID
        ctk.CTkLabel(settings_frame, text="API ID:").grid(row=0, column=0, padx=20, pady=(20, 5), sticky="w")
        self.entry_api_id = ctk.CTkEntry(settings_frame)
        self.entry_api_id.insert(0, self.config.get("api_id", ""))
        self.entry_api_id.grid(row=0, column=1, columnspan=2, padx=20, pady=(20, 5), sticky="ew")
        # API Hash
        ctk.CTkLabel(settings_frame, text="API Hash:").grid(row=1, column=0, padx=20, pady=5, sticky="w")
        self.entry_api_hash = ctk.CTkEntry(settings_frame, show="*")
        self.entry_api_hash.insert(0, self.config.get("api_hash", ""))
        self.entry_api_hash.grid(row=1, column=1, columnspan=2, padx=20, pady=5, sticky="ew")
        # Download Location
        ctk.CTkLabel(settings_frame, text="Download Location:").grid(row=2, column=0, padx=20, pady=5, sticky="w")
        self.entry_dl = ctk.CTkEntry(settings_frame)
        self.entry_dl.insert(0, self.config.get("download_dir", ""))
        self.entry_dl.grid(row=2, column=1, padx=(20, 5), pady=5, sticky="ew")
        ctk.CTkButton(settings_frame, text="Browse...", width=100, command=self.select_download_folder).grid(row=2, column=2, padx=(0, 20), pady=5)
        # Log Location
        ctk.CTkLabel(settings_frame, text="V2Ray Log Location:").grid(row=3, column=0, padx=20, pady=5, sticky="w")
        self.entry_log = ctk.CTkEntry(settings_frame)
        self.entry_log.insert(0, self.config.get("log_dir", ""))
        self.entry_log.grid(row=3, column=1, padx=(20, 5), pady=5, sticky="ew")
        ctk.CTkButton(settings_frame, text="Browse...", width=100, command=self.select_log_folder).grid(row=3, column=2, padx=(0, 20), pady=5)
        # Extension
        ctk.CTkLabel(settings_frame, text="File Extension:").grid(row=4, column=0, padx=20, pady=5, sticky="w")
        self.entry_ext = ctk.CTkEntry(settings_frame)
        self.entry_ext.insert(0, self.config.get("target_extension", ".npvt"))
        self.entry_ext.grid(row=4, column=1, columnspan=2, padx=20, pady=5, sticky="ew")
        
        # --- NEW: System Proxy Checkbox ---
        self.proxy_var = tk.BooleanVar(value=self.config.get("use_system_proxy", True))
        self.proxy_checkbox = ctk.CTkCheckBox(settings_frame, text="Use System Proxy by default", variable=self.proxy_var)
        self.proxy_checkbox.grid(row=5, column=0, columnspan=3, padx=20, pady=10, sticky="w")
        
        # Save Button
        ctk.CTkButton(settings_frame, text="Save Settings", command=self.save_settings).grid(row=6, column=0, columnspan=3, padx=20, pady=20)

    def select_download_folder(self):
        folder_path = filedialog.askdirectory(initialdir=self.entry_dl.get())
        if folder_path: self.entry_dl.delete(0, "end"); self.entry_dl.insert(0, folder_path)

    def select_log_folder(self):
        folder_path = filedialog.askdirectory(initialdir=self.entry_log.get())
        if folder_path: self.entry_log.delete(0, "end"); self.entry_log.insert(0, folder_path)

    def save_settings(self):
        self.config["api_id"] = self.entry_api_id.get()
        self.config["api_hash"] = self.entry_api_hash.get()
        self.config["download_dir"] = self.entry_dl.get()
        self.config["log_dir"] = self.entry_log.get()
        self.config["target_extension"] = self.entry_ext.get()
        self.config["use_system_proxy"] = self.proxy_var.get()
        ConfigManager.save(self.config)
        self.update_log("[i] Settings saved!")

    def toggle_bot(self):
        if self.worker and self.worker.running:
            self.update_log("[i] Stopping bot...")
            self.start_btn.configure(state="disabled")
            self.worker.running = False
            if self.worker.loop.is_running():
                asyncio.run_coroutine_threadsafe(self.worker.stop(), self.worker.loop)
        else:
            self.save_settings()
            self.worker = TelegramWorker(self, self.config)
            self.worker.start()
            self.start_btn.configure(text="Stop Bot", fg_color="red")
            self.status_label.configure(text="Status: Running", text_color="green")

    def reset_ui_state(self):
        self.start_btn.configure(text="Start Bot", fg_color="green", state="normal")
        self.status_label.configure(text="Status: Stopped", text_color="gray")

    def update_log(self, message):
        full_msg = f"[{datetime.now():%H:%M:%S}] {message}\n"
        def _update():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", full_msg)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, _update)

    def ask_input(self, title, prompt, show=None):
        result = {"value": None}
        event = threading.Event()
        
        def _ask():
            dialog = ctk.CTkInputDialog(text=prompt, title=title)
            if show == "*":
                dialog._entry.configure(show="*")
            result["value"] = dialog.get_input()
            event.set()
            
        self.after(0, _ask)
        event.wait()
        return result["value"]

if __name__ == "__main__":
    app = App()
    app.mainloop()