# MW AutoCollect (AutoCollect-xray-npvt)

MW AutoCollect is a desktop GUI application built with Python, CustomTkinter, and Telethon. It automates the process of collecting V2Ray/Xray configurations and downloading specific file types (defaulting to `.npvt`) from your Telegram chats and channels.

## Features

-   **Automated File Downloads**: Automatically downloads files with specific extensions (e.g., `.npvt`) from Telegram chats into date-organized folders.
-   **V2Ray Config Scraper**: Scans incoming messages for V2Ray protocols (`vmess`, `vless`, `trojan`, `ss`, `hy2`, `tuic`) and saves them to text files.
-   **Catch-Up Mechanism**: On startup, it checks and processes messages missed since the last run.
-   **System Proxy Support**: Automatically detects and uses your system proxy settings if enabled, useful for regions with internet restrictions.
-   **Modern GUI**: User-friendly Dark Mode interface built with CustomTkinter.

## Prerequisites

-   Python 3.8 or higher.
-   A Telegram account.
-   **Telegram API ID and Hash**: You can get these by logging into my.telegram.org and creating a new application.

## Installation

1.  **Clone or Download** this repository.
2.  **Install Dependencies**:
    Open your terminal or command prompt in the project directory and run:

    ```bash
    pip install customtkinter telethon
    ```

    *Note: `tkinter` is usually included with Python. If you are on Linux and get an error, you may need to install `python3-tk`.*

## Usage

1.  **Run the Application**:
    ```bash
    python main.py
    ```

2.  **Configure Settings**:
    -   Go to the **Settings** tab in the GUI.
    -   **API ID**: Enter your Telegram API ID.
    -   **API Hash**: Enter your Telegram API Hash.
    -   **Download Location**: Choose where you want files to be saved.
    -   **V2Ray Log Location**: Choose where scraped config text files should be saved.
    -   **File Extension**: Default is `.npvt`, but you can change this to any extension you wish to monitor.
    -   **Use System Proxy**: Check this if you need to connect to Telegram via your system's proxy/VPN.
    -   Click **Save Settings**.

3.  **Start the Bot**:
    -   Click **Start Bot** on the sidebar.
    -   If it is your first time connecting, a popup will ask for your **Phone Number** (international format, e.g., `+1234567890`).
    -   Enter the **Verification Code** sent to your Telegram app.
    -   If you have Two-Step Verification (2FA) enabled, you will be asked for your password.

4.  **Operation**:
    -   The bot will first "catch up" on missed messages.
    -   It will then listen for new messages in real-time.
    -   Logs are displayed in the **Logs** tab.

## Configuration File

The application creates a `config.json` file in the same directory to store your settings.

```json
{
    "api_id": "YOUR_ID",
    "api_hash": "YOUR_HASH",
    "download_dir": "...",
    "log_dir": "...",
    "target_extension": ".npvt",
    "use_system_proxy": true,
    "last_run": 1700000000.0
}
```

## Disclaimer

This tool is for educational and personal use only. Please respect the terms of service of Telegram and the privacy of the chats you are monitoring.