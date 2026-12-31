"""SMSBridge: text patients from a scanned WinRx receipt. `--demo` sends nothing."""
import getpass
import logging
import socket
import sys

import customtkinter as ctk

from config import CONFIG_DIR, Config


def main(argv=None) -> None:
    demo = "--demo" in (sys.argv[1:] if argv is None else argv)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                        filename=CONFIG_DIR / "smsbridge.log", encoding="utf-8")
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")

    from demo import demo_service
    from db.store import SqlStore
    from db.winrx import WinRxLookup
    from service import Service
    from ui.app import App

    config = Config.load()
    if demo:
        service = demo_service()
    else:
        service = Service(SqlStore(config), WinRxLookup(config),
                          pc_name=socket.gethostname(), user=getpass.getuser())
    App(config, service, demo).mainloop()


if __name__ == "__main__":
    main()
