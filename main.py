"""Launch one local poker table. Run with --help for configuration."""

import argparse
import ipaddress
import socket
import threading
import time
import webbrowser

import uvicorn

from poker.server import create_app


def local_ipv4() -> str:
    # UDP connect selects a route without sending a packet or requiring Internet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            for address in socket.gethostbyname_ex(socket.gethostname())[2]:
                if not address.startswith("127."):
                    return address
        except OSError:
            pass
    return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="Physical cards. Digital chips.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--advertise-ip", help="Wi-Fi IPv4 address shown to players")
    parser.add_argument(
        "--bind", default="0.0.0.0", help="Listen address (default: all network interfaces)"
    )
    parser.add_argument("--database", default="data/table.sqlite3")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be from 1 to 65535.")
    address = args.advertise_ip or local_ipv4()
    try:
        ipaddress.IPv4Address(address)
    except ValueError:
        parser.error("--advertise-ip must be an IPv4 address.")
    player_url = f"http://{address}:{args.port}/"
    host_url = f"http://127.0.0.1:{args.port}/host"
    print(
        f"\n  TABLE  /  Physical cards. Digital chips.\n\n  Players: {player_url}\n  Host:    {host_url}\n",
        flush=True,
    )
    if address.startswith("127."):
        print(
            "  No LAN address detected. Use --advertise-ip YOUR_WIFI_IP for phones.\n", flush=True
        )
    app = create_app(args.database, player_url)
    server = uvicorn.Server(
        uvicorn.Config(app, host=args.bind, port=args.port, proxy_headers=False, ws_max_size=16_384)
    )
    if not args.no_browser:

        def open_when_ready() -> None:
            while not server.started and not server.should_exit:
                time.sleep(0.1)
            if server.started:
                webbrowser.open(host_url)

        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
